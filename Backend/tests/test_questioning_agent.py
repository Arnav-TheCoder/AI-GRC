import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Assessment, Question, User
from app.routes.assessments import start_agent
from app.routes.assessments import _make_follow_up, _question_payload


class AdaptiveQuestionnaireTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()
        self.user = User(
            full_name="Test User",
            email="test@example.com",
            organization="Example",
            password_hash="test-hash",
        )
        self.session.add(self.user)
        self.session.commit()
        self.assessment = Assessment(
            owner_id=self.user.id,
            company_name="Example",
            model_name="Example model",
            model_type="Classifier",
            intended_use="Prioritize support tickets",
            deployment_context="Internal staff",
        )
        self.session.add(self.assessment)
        self.session.commit()

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def test_vague_answer_creates_targeted_follow_up(self):
        question = Question(
            assessment_id=self.assessment.id,
            domain="Security",
            question="What security testing has been completed?",
        )
        self.session.add(question)
        self.session.commit()

        follow_up = _make_follow_up(
            question, "Not tested yet", "", self.session, self.assessment.id
        )
        self.assertIsNotNone(follow_up)
        self.assertIn("scans", follow_up.lower())

    def test_detailed_answer_does_not_create_follow_up(self):
        question = Question(
            assessment_id=self.assessment.id,
            domain="Governance",
            question="Who owns this system?",
        )
        self.session.add(question)
        self.session.commit()

        answer = (
            "The Head of Data Governance is accountable. The AI Review Board "
            "approves deployment and material changes every quarter."
        )
        self.assertIsNone(
            _make_follow_up(question, answer, "Approval minutes, 2026-11-10", self.session, self.assessment.id)
        )

    def test_follow_up_does_not_create_an_unbounded_chain(self):
        follow_up_question = Question(
            assessment_id=self.assessment.id,
            domain="Privacy",
            question="Follow-up: Please identify the data types and retention controls.",
        )
        self.session.add(follow_up_question)
        self.session.commit()

        self.assertIsNone(
            _make_follow_up(follow_up_question, "Still unknown", "", self.session, self.assessment.id)
        )

    def test_completed_interview_stays_completed_when_reopened(self):
        start_agent(self.assessment.id, self.session, self.user)
        questions = self.session.query(Question).filter_by(assessment_id=self.assessment.id).all()
        for question in questions:
            question.answer = (
                "The accountable team documents this control, reviews it every quarter, "
                "and records approval decisions in the governance register."
            )
            question.evidence_note = "Governance register, reviewed 2026-12-01."
            question.status = "answered"
        self.session.commit()

        summary = start_agent(self.assessment.id, self.session, self.user)
        self.assertTrue(summary["complete"])
        self.assertEqual(self.assessment.status, "Questionnaire completed")

    def test_questionnaire_progress_and_evidence_gaps(self):
        self.session.add_all([
            Question(assessment_id=self.assessment.id, domain="Data", question="Q1", answer="Answered"),
            Question(assessment_id=self.assessment.id, domain="Security", question="Q2"),
        ])
        self.session.commit()
        result = _question_payload(
            self.session.query(Question).filter_by(assessment_id=self.assessment.id).all()
        )
        self.assertEqual(result["answered"], 1)
        self.assertEqual(result["open"], 1)
        self.assertEqual(result["evidence_gaps"], 1)
        self.assertFalse(result["complete"])


if __name__ == "__main__":
    unittest.main()
