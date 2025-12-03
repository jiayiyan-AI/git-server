from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # 服务配置
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # 仓库存储路径
    REPO_BASE_PATH: str = "./repositories"

    # 鉴权配置（预留）
    AUTH_ENABLED: bool = False
    AUTH_SECRET_KEY: str = ""

    class Config:
        env_file = ".env"


settings = Settings()
