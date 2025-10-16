import torch
import torch.nn as nn
import torch.distributions as dist
from collections import defaultdict

class Actor(nn.Module):
    def __init__(self, state_dim, num_locations, action_dim_continuous):
        super(Actor, self).__init__()
        self.fc1 = nn.Linear(state_dim, 128)
        #3 têtes catégorielles (Linear(128, 4) chacune) pour les placements de m1/m2/m3 (softmax)
        self.fc_placement1 = nn.Linear(128, num_locations)
        self.fc_placement2 = nn.Linear(128, num_locations)
        self.fc_placement3 = nn.Linear(128, num_locations)
        #2 têtes continues : mean = Linear(128, 3) (sigmoïde), log_std = Linear(128, 3) (borné)
        #elles paramètrent 3 gaussiennes (une fraction par microservice).
        self.fc_mean = nn.Linear(128, action_dim_continuous)
        self.fc_log_std = nn.Linear(128, action_dim_continuous)

    def forward(self, x):
        x = torch.relu(self.fc1(x))
        placement_probs1 = torch.softmax(self.fc_placement1(x), dim=-1)
        placement_probs2 = torch.softmax(self.fc_placement2(x), dim=-1)
        placement_probs3 = torch.softmax(self.fc_placement3(x), dim=-1)
        mean = torch.sigmoid(self.fc_mean(x))
        log_std = self.fc_log_std(x).clamp(-10, 2)
        return placement_probs1, placement_probs2, placement_probs3, mean, log_std

class Critic(nn.Module):
    #state_dim → 128 → 1 pour approximer V(s).
    def __init__(self, state_dim):
        super(Critic, self).__init__()
        self.fc1 = nn.Linear(state_dim, 128)
        self.fc2 = nn.Linear(128, 1)

    def forward(self, x):
        x = torch.relu(self.fc1(x))
        return self.fc2(x)

class A2CPlacement:
    def __init__(self, cloud_node, gateway_by_mobile, cloud_mode=False, env=None, mobiles=None):
        self.cloud = cloud_node
        self.gw_by_mobile = gateway_by_mobile
        self.cloud_mode = cloud_mode
        self.env = env
        self.mobiles = mobiles or []              
        self.state_dim = 4                        # état est un vecteur de 4 charges(mobile, gateway, proxy, cloud).
        self.num_locations = 4                    # chaque microservice peut être placé sur 4 lieux.
        self.action_dim_continuous = 3            #il y a 3 fractions continues (une par microservice m1/m2/m3)
        self.actor  = Actor(self.state_dim, self.num_locations, self.action_dim_continuous) #Actor neuronal network
        self.critic = Critic(self.state_dim)
        self.opt_actor = torch.optim.Adam(self.actor.parameters(), lr=0.0001)
        self.opt_critic = torch.optim.Adam(self.critic.parameters(), lr=0.0002)
        torch.nn.utils.clip_grad_norm_(self.actor.parameters(), max_norm=1.0)
        torch.nn.utils.clip_grad_norm_(self.critic.parameters(), max_norm=1.0)
        self.gamma = 0.99
        self.last_state = defaultdict(lambda: None)
        self.last_action = defaultdict(lambda: None)

    def get_state(self, mobile_id):
        gw = self.gw_by_mobile[mobile_id]
        proxy = gw.parent
        cloud = self.cloud
        mobile = self.mobiles[mobile_id]

        load_mobile = getattr(mobile, 'load', 0.5)
        load_gw     = getattr(gw,     'load', 0.5)
        load_proxy  = getattr(proxy,  'load', 0.5)
        load_cloud  = getattr(cloud,  'load', 0.5)

        return torch.tensor([load_mobile, load_gw, load_proxy, load_cloud], dtype=torch.float32)

    def place_for_mobile(self, mobile_id):
        state = self.get_state(mobile_id)
        self.last_state[mobile_id] = state
        placement_probs1, placement_probs2, placement_probs3, mean, log_std = self.actor(state)

        placement1 = torch.multinomial(placement_probs1, 1).item()
        placement2 = torch.multinomial(placement_probs2, 1).item()
        placement3 = torch.multinomial(placement_probs3, 1).item()
        placements = [placement1, placement2, placement3]

        std = torch.exp(log_std)
        fractions_dist = dist.Normal(mean, std)
        fractions = fractions_dist.sample().clamp(0.1, 1.0)
        # Normalize fractions
        fractions_sum = fractions.sum()
        if fractions_sum > 1.0:
            fractions = fractions / fractions_sum  # Ensure sum ≤ 1.0
        self.last_action[mobile_id] = (placements, fractions)
        gw = self.gw_by_mobile[mobile_id]
        proxy = gw.parent
        mob   = self.mobiles[mobile_id]
        def pick_node(p):
            if p == 0: return mob
            if p == 1: return gw
            if p == 2: return proxy
            return self.cloud

        nodes = {
            "m1": pick_node(placements[0]),
            "m2": pick_node(placements[1]),
            "m3": pick_node(placements[2]),
        }

        result = {
            "client": "mobile",
            "m1": nodes["m1"],
            "m2": nodes["m2"],
            "m3": nodes["m3"],
            "gw": gw,
            "fractions": {
                "m1": fractions[0].item(),
                "m2": fractions[1].item(),
                "m3": fractions[2].item()
            }
        }

        print(f"Mobile {mobile_id} - Time: {self.env.now:.1f}s, Placements: {placements}, Fractions: {result['fractions']}")
        return result

    def update(self, mobile_id, metrics):
        # metrics: {"total_latency": ..., "t_up": ..., "t_fog_proc": ..., "t_fix": ..., "energy": ...}  # Ajout energy
        if self.last_state[mobile_id] is None:
            return
        state = self.last_state[mobile_id]
        placements, fractions = self.last_action[mobile_id]

        total_latency = float(metrics.get("total_latency", 0.0))
        t_up = float(metrics.get("t_up", 0.0))
        t_fog = float(metrics.get("t_fog_proc", 0.0))
        t_fix = float(metrics.get("t_fix", 0.0))
        energy = float(metrics.get("energy", 0.0))  # Nouveau : Énergie locale (Joules)

        # Rewards alignés avec le papier : Inclut énergie dans r_w (coût total)
        # Signs négatifs pour minimiser (plus petit coût → meilleure récompense)
        r_w = - (total_latency + energy)  # Coût total : latence + énergie (seulement si local, comme papier)
        r_b = - t_up                      # Upload latency
        r_f = - (-t_up + t_fog)            # Fog processing + upload (match exact papier)

        # Reward total (pondéré si besoin ; papier n'a pas de poids explicites)
        reward = r_w + r_b + r_f

        next_state = self.get_state(mobile_id)
        value      = self.critic(state)
        next_value = self.critic(next_state).detach()
        advantage  = torch.tensor(reward, dtype=torch.float32) + self.gamma * next_value - value

        # --- policy log-prob with Categorical; fractions via Normal as before ---
        placement_probs1, placement_probs2, placement_probs3, mean, log_std = self.actor(state)

        pi1 = torch.distributions.Categorical(probs=placement_probs1)
        pi2 = torch.distributions.Categorical(probs=placement_probs2)
        pi3 = torch.distributions.Categorical(probs=placement_probs3)

        log_prob_placement = (
            pi1.log_prob(torch.tensor(placements[0])) +
            pi2.log_prob(torch.tensor(placements[1])) +
            pi3.log_prob(torch.tensor(placements[2]))
        )

        fractions_dist = dist.Normal(mean, torch.exp(log_std))
        log_prob_fractions = fractions_dist.log_prob(fractions).sum()

        actor_loss  = -(log_prob_placement + log_prob_fractions) * advantage.detach()
        critic_loss = advantage.pow(2)

        self.opt_actor.zero_grad()
        actor_loss.backward()
        torch.nn.utils.clip_grad_norm_(self.actor.parameters(), max_norm=1.0)  # clip per step
        self.opt_actor.step()

        self.opt_critic.zero_grad()
        critic_loss.backward()
        torch.nn.utils.clip_grad_norm_(self.critic.parameters(), max_norm=1.0)  # clip per step
        self.opt_critic.step()

        print(
            f"Mobile {mobile_id} - Time: {self.env.now:.1f}s, "
            f"r_w={r_w:.4f}, r_b={r_b:.4f}, r_f={r_f:.4f}, "
            f"ActorLoss={actor_loss.item():.4f}, CriticLoss={critic_loss.item():.4f}, "
            f"Placements={placements}, Fractions={[f'{f.item():.2f}' for f in fractions]}"
        )

        self.last_state[mobile_id]  = None
        self.last_action[mobile_id] = None