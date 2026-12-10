from app.models.candidate import Candidate
from app.repositories.base import Repository


class CandidateRepository(Repository):
    model = Candidate
