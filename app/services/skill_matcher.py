"""Deterministic comparison of canonical skills across every occupation."""

from app.schemas.analysis import SkillMatchResult, SkillRequirementMatch
from app.schemas.job import JobData, JobSkillRequirement, SkillRequirementGroup
from app.schemas.resume import ResumeData
from app.schemas.skill import NormalizedSkill
from app.services.requirement_rules import resolve_requirement_level
from app.utils.text_cleaner import comparison_key


class SkillMatcher:
    """Compare normalized names only; alias resolution belongs to the normalizer."""

    def match(self, resume: ResumeData, job: JobData) -> SkillMatchResult:
        # Revalidate copies: callers can mutate Pydantic models after creation.
        resume = ResumeData.model_validate(resume.model_dump())
        job = JobData.model_validate(job.model_dump())
        if resume.technical_skills and not resume.normalized_skills:
            raise ValueError("normalize resume skills into normalized_skills before matching")
        candidate: dict[str, NormalizedSkill] = {}
        for skill in resume.normalized_skills:
            candidate.setdefault(comparison_key(skill.normalized_name), skill)

        job_skills: dict[str, JobSkillRequirement] = {}
        levels = {}
        for skill in job.normalized_skills:
            key = comparison_key(skill.normalized_name)
            levels.setdefault(key, []).append(skill.requirement_level)
            if key not in job_skills:
                job_skills[key] = skill.model_copy(deep=True)
            else:
                record = job_skills[key]
                record.evidence = list(dict.fromkeys([*record.evidence, *skill.evidence]))
        notes = list(job.parsing_notes)
        for key, skill in job_skills.items():
            skill.requirement_level = resolve_requirement_level(levels[key])
            if len(set(levels[key]) - {"unspecified"}) > 1 and skill.requirement_level == "unspecified":
                notes.append("Conflicting priorities: " + skill.normalized_name)

        groups = list(job.skill_requirement_groups)
        grouped_names = {comparison_key(option) for group in groups for option in group.options}
        # An explicit group replaces its members' flat mention records. A skill
        # that is independently mandatory too can be represented by a singleton group.
        groups.extend(SkillRequirementGroup(
            options=[skill.normalized_name], requirement_level=skill.requirement_level,
            evidence=skill.evidence,
        ) for key, skill in job_skills.items() if key not in grouped_names)

        distinct: dict[frozenset[str], SkillRequirementGroup] = {}
        group_levels = {}
        for group in groups:
            identity = frozenset(comparison_key(option) for option in group.options)
            group_levels.setdefault(identity, []).append(group.requirement_level)
            if identity not in distinct:
                distinct[identity] = group.model_copy(deep=True)
            else:
                record = distinct[identity]
                record.evidence = list(dict.fromkeys([*record.evidence, *group.evidence]))

        result = SkillMatchResult(review_notes=notes)
        for identity, group in distinct.items():
            level = resolve_requirement_level(group_levels[identity])
            keys = [comparison_key(option) for option in group.options]
            record = SkillRequirementMatch(
                options=[NormalizedSkill.model_validate(job_skills[key].model_dump(
                    exclude={"requirement_level", "evidence"})) for key in keys],
                matched_skills=[candidate[key] for key in keys if key in candidate],
                evidence=group.evidence,
            )
            if len(set(group_levels[identity]) - {"unspecified"}) > 1 and level == "unspecified":
                result.review_notes.append("Conflicting priorities: " + " or ".join(group.options))
            if level in {"required", "preferred"}:
                bucket = f"{'matched' if record.is_matched else 'missing'}_{level}"
                getattr(result, bucket).append(record)
            else:
                getattr(result, level).append(record)

        # Explicitly optional/unspecified JD mentions are not called 'extra'.
        result.extra_skills = [skill for key, skill in candidate.items() if key not in job_skills]
        result.review_notes = list(dict.fromkeys(result.review_notes))
        return SkillMatchResult.model_validate(result.model_dump())


def match_skills(resume: ResumeData, job: JobData) -> SkillMatchResult:
    return SkillMatcher().match(resume, job)
