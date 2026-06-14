"""种子数据脚本：批量造素材并写入预置指标。

执行：python -m app.seed [数量]
目标数量优先级：命令行参数 > 环境变量 SEED_ASSETS > 默认值。固定随机种子保证可复现。
"""
import os
import random
import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.models import Asset, MetricConfig

random.seed(42)

DEFAULT_ASSET_COUNT = 50_000  # 默认造数量，可用环境变量 SEED_ASSETS 或命令行参数覆盖
BATCH_SIZE = 2_000            # 批量插入分批大小，避免单条 SQL 参数过大

UPLOADERS = ["张三", "李四", "王五", "赵六", "钱七", "孙八"]
CITIES = ["上海", "北京", "杭州", "广州", "深圳", "成都", "武汉"]
PLATFORMS = ["抖音", "快手", "小红书", "视频号", "哔哩哔哩", "微博"]
PLATFORM_DURATION = {"抖音": 20, "快手": 45, "小红书": 60, "视频号": 35, "哔哩哔哩": 120, "微博": 25}
TAG_POOL = ["活动", "短视频", "教程", "产品", "测评", "直播"]
STATUS_WEIGHTS = [("approved", 0.6), ("pending", 0.25), ("rejected", 0.15)]


def _weighted_status() -> str:
    r = random.random()
    acc = 0.0
    for s, w in STATUS_WEIGHTS:
        acc += w
        if r <= acc:
            return s
    return "approved"


def seed_assets(db, n: int) -> None:
    """追加 n 条素材。id 从当前最大序号接着排，避免与已有数据冲突；分批批量插入。"""
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    upload_days = (datetime(2026, 7, 1, tzinfo=timezone.utc) - base).days
    existing = db.scalar(select(func.count()).select_from(Asset)) or 0
    rows: list[dict] = []
    for k in range(1, n + 1):
        i = existing + k  # 全局序号：保证 asset_id 唯一 + 维度均匀轮转
        uploader = UPLOADERS[i % len(UPLOADERS)]
        # 让不同上传人文件大小有明显差异（指标②有区分度）
        size_base = (UPLOADERS.index(uploader) + 1) * 50_000_000
        platform = PLATFORMS[i % len(PLATFORMS)]
        # 让不同平台时长分布不同（指标③有区分度）
        dur = PLATFORM_DURATION[platform] + random.randint(-5, 5)
        tags = random.sample(TAG_POOL, random.randint(1, 3))
        rows.append(dict(
            asset_id=f"A{10000 + i}",
            title=f"素材{i}",
            uploader=uploader,
            uploaded_at=base + timedelta(days=random.randint(0, upload_days), hours=random.randint(0, 23)),
            file_size_bytes=size_base + random.randint(0, 20_000_000),
            status=_weighted_status(),
            tags=tags,
            city=CITIES[i % len(CITIES)],
            platform=platform,
            duration_seconds=dur,
        ))
        # 攒够一批就写库，控制内存与单条 SQL 体积
        if len(rows) >= BATCH_SIZE:
            db.bulk_insert_mappings(Asset, rows)
            db.commit()
            rows.clear()
    if rows:
        db.bulk_insert_mappings(Asset, rows)
        db.commit()


PRESET_METRICS = [
    dict(name="各审核状态素材数量", description="审核数据概览", source_dataset="assets",
         measures=[{"aggregation": "count", "field": None}], dimensions=["status"], filters=[],
         order_by=[{"field": "count", "dir": "desc"}]),
    dict(name="已通过素材各上传人平均文件大小", description="各上传人产出体量对比",
         source_dataset="assets",
         measures=[{"aggregation": "avg", "field": "file_size_bytes"}],
         dimensions=["uploader"],
         filters=[{"field": "status", "op": "eq", "value": "approved"}],
         order_by=[{"field": "avg_file_size_bytes", "dir": "desc"}]),
    dict(name="各投放平台已通过素材平均时长", description="判断各平台更适合投长/短视频",
         source_dataset="assets",
         measures=[{"aggregation": "avg", "field": "duration_seconds"}],
         dimensions=["platform"],
         filters=[{"field": "status", "op": "eq", "value": "approved"}],
         order_by=[{"field": "avg_duration_seconds", "dir": "desc"}]),
    dict(name="各上传人素材数量与平均文件大小", description="多度量示例",
         source_dataset="assets",
         measures=[{"aggregation": "count", "field": None},
                   {"aggregation": "avg", "field": "file_size_bytes"}],
         dimensions=["uploader"], filters=[],
         order_by=[{"field": "count", "dir": "desc"}]),
]


def seed_metrics(db) -> None:
    for cfg in PRESET_METRICS:
        exists = db.scalar(select(MetricConfig).where(MetricConfig.name == cfg["name"]))
        if not exists:
            db.add(MetricConfig(**cfg))
    db.commit()


def _target_count() -> int:
    # 优先级：命令行参数 > 环境变量 SEED_ASSETS > 默认值
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        return int(sys.argv[1])
    return int(os.getenv("SEED_ASSETS", DEFAULT_ASSET_COUNT))


def main() -> None:
    target = _target_count()
    db = SessionLocal()
    try:
        current = db.scalar(select(func.count()).select_from(Asset)) or 0
        if current < target:
            seed_assets(db, target - current)
            print(f"seed assets: {current} -> {target} (+{target - current})")
        else:
            print(f"seed assets: 已有 {current} 条，>= 目标 {target}，跳过")
        seed_metrics(db)
        print("seed done")
    finally:
        db.close()


if __name__ == "__main__":
    main()
