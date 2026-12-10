from app.models.analysis import Analysis
from app.repositories.base import Repository


class AnalysisRepository(Repository):
    model = Analysis
