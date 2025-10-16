# 🧠 Reinforcement Learning–Based iFogSim (Python)

This project implements a **reinforcement learning (RL)**–driven fog computing simulation environment inspired by **iFogSim**, fully reimplemented in **Python** using a modular, extensible architecture.  
It models **IoT–Fog–Cloud hierarchies**, **mobility**, **dynamic module placement**, and **energy-aware orchestration** using **deep reinforcement learning**.

---

## 🚀 Project Overview

The simulation emulates a **cardiovascular health monitoring application** running across a hierarchical network of:
- **Cloud nodes**
- **Proxy servers**
- **Gateways**
- **Mobile/IoT devices**

Each node can host different microservices (`m1`, `m2`, `m3`) of the application workflow.  
A **Reinforcement Learning agent** dynamically decides the placement of these modules to **optimize latency, energy consumption, and migration cost** during user mobility.

---

## ⚙️ Key Features

- **Dynamic Module Placement** using Actor–Critic Reinforcement Learning (A2C or DDPG style)
- **Mobility Management** for mobile IoT nodes based on realistic datasets
- **Energy Consumption Modeling** for cloud, fog, and edge layers
- **Performance Metrics Collection**:
  - Application loop latency
  - Tuple execution delay
  - Energy per node
  - Migration count
  - Cloud cost and network usage
- **Mobility Traces** from realistic CSV datasets (`random_usersLocation-melbCBD_X.csv`)
