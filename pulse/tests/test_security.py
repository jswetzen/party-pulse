import pytest
from django.contrib.auth.models import User
from django.core.cache import cache

from pulse.login_throttle import MAX_FAILURES
from pulse.models import Question, Respondent, Response

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def respondent():
    return Respondent.objects.create(age=30, sex="male", side="groom", relation="friend")


def _login(client, path, password, ip):
    return client.post(path, {"username": "host", "password": password}, HTTP_X_FORWARDED_FOR=ip)


@pytest.mark.parametrize("path", ["/host/login/", "/admin/login/"])
def test_login_is_refused_after_too_many_failures(client, path):
    User.objects.create_superuser("host", password="correct-horse")
    for _ in range(MAX_FAILURES):
        assert _login(client, path, "wrong", "203.0.113.5").status_code == 200

    assert _login(client, path, "correct-horse", "203.0.113.5").status_code == 200
    assert "_auth_user_id" not in client.session

    # The first entries are the client's own claim; another real address isn't affected.
    assert _login(client, path, "correct-horse", "203.0.113.5, 198.51.100.7").status_code == 302


@pytest.mark.parametrize("value", ["nan", "inf", "-inf", "1e999"])
def test_number_answers_must_be_finite(client, respondent, value):
    question = Question.objects.create(text_sv="Hur många?", type=Question.Type.NUMBER, status=Question.Status.LIVE)

    response = client.post(f"/r/{respondent.id}/answer/{question.id}/", {"answer": value})

    assert response.status_code == 200
    assert not Response.objects.filter(question=question).exists()


def test_suggestions_are_limited_in_length_and_number(client, respondent):
    url = f"/r/{respondent.id}/suggest/"
    client.post(url, {"text_sv": "x" * 5000})
    for i in range(40):
        client.post(url, {"text_sv": f"Fråga {i}"})

    suggestions = Question.objects.filter(suggested_by_respondent=respondent)
    assert suggestions.count() == 20
    assert max(len(q.text_sv) for q in suggestions) == 300
