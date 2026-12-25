import secrets

from sqlalchemy import BigInteger, Column, MetaData, String, Table, Text

meta = MetaData()
# to 和 text 是用能力 vault 封好的。时间是毫秒
queue = Table(
    "mail_queue", meta,
    Column("id", String(32), primary_key=True, default=lambda: secrets.token_hex(16)),
    Column("key", String(80), nullable=False, unique=True),
    Column("to", Text, nullable=False),
    Column("subject", String(200), nullable=False),
    Column("text", Text, nullable=False),
    Column("stop", String(300), nullable=False, default=""),
    Column("count", BigInteger, nullable=False, default=1),
    Column("tries", BigInteger, nullable=False, default=0),
    Column("after", BigInteger, nullable=False),
    Column("error", String(200)),  # 上次为什么没发出去，不含地址
)
