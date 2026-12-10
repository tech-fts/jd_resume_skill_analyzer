"""Backend application. Start with: uvicorn app.main:create_app --factory"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api import analysis, dashboard, job_descriptions, resumes
from app.api.body_limit import BodyLimit
from app.core.config import BackendSettings, ParsingSettings
from app.database.connection import open_database
from app.services.jd_parser import JDParser
from app.services.parser_factory import create_resume_parser


def create_app(settings: BackendSettings | None = None, parsing: ParsingSettings | None = None) -> FastAPI:
    # Read environment at factory invocation, not module import.
    settings = settings or BackendSettings.from_env()

    @asynccontextmanager
    async def lifespan(application):
        application.state.settings = settings
        application.state.resume_parser = create_resume_parser(parsing)
        application.state.job_parser = JDParser(application.state.resume_parser.skills)
        engine, sessions = open_database(application.state.settings.database_path)
        application.state.sessions = sessions
        try:
            yield
        finally:
            engine.dispose()

    application = FastAPI(title="JD Resume Skill Analyzer", version="1.0.0", lifespan=lifespan)
    application.add_middleware(BodyLimit, max_bytes=max(settings.max_upload_bytes + 64 * 1024,
                                                       settings.max_text_chars * 6 + 1024))

    @application.exception_handler(ValueError)
    async def invalid_document(request: Request, exc: ValueError):
        # Validation details may include document contents; return a safe summary.
        return JSONResponse(status_code=422, content={"detail": "Document could not be parsed. Check its text, format, and OCR setup."})

    @application.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        errors = [{"loc": error["loc"], "msg": error["msg"], "type": error["type"]} for error in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": errors})

    @application.get("/health", tags=["Health"])
    def health():
        return {"status": "ok"}

    for router in (resumes.router, job_descriptions.router, analysis.router, dashboard.router):
        application.include_router(router)
    return application
