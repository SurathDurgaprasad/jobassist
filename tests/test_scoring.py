from jobassist.scoring import score_match
from tests.conftest import TODAY

COMPONENTS = {
    "required_skills", "nice_to_have_skills", "years_of_experience",
    "education_certifications", "domain_keywords", "seniority",
}


def test_score_is_bounded_and_explainable(qa_resume, qa_job):
    m = score_match(qa_resume, qa_job, today=TODAY)
    assert 0 <= m.total <= 100
    assert {c.name for c in m.components} == COMPONENTS
    for c in m.components:
        assert 0.0 <= c.ratio <= 1.0
        assert c.detail  # every component explains itself
    applicable = [c for c in m.components if c.applicable]
    assert round(sum(c.points for c in applicable)) == m.total


def test_good_fit_scores_higher_than_poor_fit(qa_resume, da_resume, qa_job, da_job):
    good = score_match(qa_resume, qa_job, today=TODAY).total
    poor = score_match(da_resume, qa_job, today=TODAY).total
    assert good > poor + 30
    assert score_match(da_resume, da_job, today=TODAY).total > score_match(qa_resume, da_job, today=TODAY).total


def test_required_skills_detail_lists_matched_and_missing(qa_resume, qa_job):
    m = score_match(qa_resume, qa_job, today=TODAY)
    req = m.component("required_skills")
    assert "javascript" in req.matched  # resume says JS, job says JavaScript
    # "Jenkins or GitHub Actions" is satisfied by Jenkins, so GitHub Actions is not a gap
    assert "github actions" not in req.missing
    assert "jenkins" in req.matched


def test_years_component(qa_resume, sdet_job, qa_job):
    assert score_match(qa_resume, qa_job, today=TODAY).component("years_of_experience").ratio == 1.0
    assert score_match(qa_resume, sdet_job, today=TODAY).component("years_of_experience").ratio < 1.0


def test_seniority_component(qa_resume, qa_job, sdet_job):
    assert score_match(qa_resume, qa_job, today=TODAY).component("seniority").ratio == 1.0
    assert score_match(qa_resume, sdet_job, today=TODAY).component("seniority").ratio < 1.0


def test_education_component_counts_degree_and_cert(qa_resume, qa_job):
    edu = score_match(qa_resume, qa_job, today=TODAY).component("education_certifications")
    assert edu.ratio == 1.0
