from typing import TYPE_CHECKING

from sqlalchemy import Column, ForeignKey, Float, BigInteger, String, Boolean  # noqa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from db.base_class import Base  # noqa

# if TYPE_CHECKING:
#     from .reg import Reg  # noqa: F401


class Service(Base):
    id = Column(BigInteger, primary_key=True, index=True)
    alias = Column(String, unique=True, index=True)
    name = Column(String, index=True)
    cost_1 = Column(Float, default=0)  # Account Cost
    cost_2 = Column(Float, default=0)  # Message Cost
    cost_3 = Column(Float, default=0, server_default='0')  # Code Cost
    color_bg = Column(String, default='#d9d9d9')
    color_txt = Column(String, default='#424242')
    columns = Column(JSONB, nullable=False, server_default='[]', default=[])
    is_active = Column(Boolean, default=True, index=True)
    # regs = relationship('Reg', back_populates='number', lazy='joined')
