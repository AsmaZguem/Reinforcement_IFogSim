from dataclasses import dataclass

@dataclass
class AppConfig:
    app_id: str
    sensor_transmission_time_sec: float
    number_of_mobile_users: int

    @staticmethod
    def from_dict(d: dict) -> "AppConfig":
        return AppConfig(
            app_id=d.get("app_id","Cardio"),
            sensor_transmission_time_sec=float(d.get("sensor_period_s",10.0)),
            number_of_mobile_users=int(d.get("number_of_mobile_users",5)),
        )
