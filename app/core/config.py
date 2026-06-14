"""应用配置。

所有配置优先从环境变量或 .env 读取，字段名由 pydantic-settings 自动映射为大写
环境变量，例如 database_url 对应 DATABASE_URL。
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    """运行时配置集合。

    extra="ignore" 允许 .env 中存在 Docker Compose 等非后端直接使用的变量，
    避免部署模板和本地开发模板互相干扰。
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # 数据库与 worker 配置：本地开发默认连 datacraft，测试库由 test_database_url 派生。
    database_url: str = "postgresql+psycopg2://lvjiayu@localhost:5432/datacraft"
    worker_enabled: bool = True
    worker_poll_interval: float = 1.0
    worker_batch_size: int = 5
    orphan_timeout_seconds: int = 300

    # OpenAI 兼容的聊天补全配置；当前 README 推荐 DeepSeek。
    llm_api_key: str | None = None
    llm_base_url: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-v4-pro"

    @property
    def test_database_url(self) -> str:
        # 测试库自动派生：主库名 + "_test"，无需单独配置；测试库不存在时由 conftest 自动创建
        url = make_url(self.database_url)
        return str(url.set(database=f"{url.database or 'datacraft'}_test"))


settings = Settings()
