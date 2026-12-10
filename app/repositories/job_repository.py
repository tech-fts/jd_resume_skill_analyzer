from app.models.job import Job
from app.repositories.base import Repository


class JobRepository(Repository):
    model = Job
