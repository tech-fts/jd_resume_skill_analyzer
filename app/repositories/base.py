"""Common owner-scoped storage operations."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session


class Repository:
    model = None

    def __init__(self, session: Session, owner: str):
        self.session, self.owner = session, owner

    def create(self, data: dict, **links):
        record = self.model(owner=self.owner, data=data, **links)
        self.session.add(record)
        self.session.commit()
        return record

    def get(self, identifier: str):
        return self.session.scalar(select(self.model).where(
            self.model.id == identifier, self.model.owner == self.owner))

    def list(self, limit: int = 50, offset: int = 0):
        return list(self.session.scalars(select(self.model).where(self.model.owner == self.owner)
                    .order_by(self.model.created_at.desc(), self.model.id).limit(limit).offset(offset)))

    def count(self) -> int:
        return self.session.scalar(select(func.count()).select_from(self.model).where(self.model.owner == self.owner))

    def delete(self, identifier: str) -> bool:
        record = self.get(identifier)
        if record is None:
            return False
        self.session.delete(record)
        self.session.commit()
        return True
