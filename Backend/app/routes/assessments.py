import json
import os
import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Assessment, Upload, User
from ..security import get_current_user
from ..schemas import AssessmentCreate, AssessmentOut
from ..config import settings
from ..services.zip_inspector import inspect_zip
from ..services.assessment_engine import run_preliminary_assessment
from ..services.dataset_inspector import inspect_csv

router = APIRouter(prefix="/api/assessments", tags=["assessments"])
ALLOWED_DATASET_KINDS = {"training", "validation", "test"}

def get_assessment_or_404(db: Session, assessment_id: int, user: User):
    item = db.query(Assessment).filter(Assessment.id == assessment_id, Assessment.owner_id == user.id).first()
    if not item:
        raise HTTPException(404, "Assessment not found")
    return item

def save_upload(file: UploadFile, assessment_id: int, kind: str):
    os.makedirs(settings.upload_dir, exist_ok=True)
    max_bytes = settings.max_upload_mb * 1024 * 1024
    stored = f"{assessment_id}_{kind}_{uuid.uuid4().hex}"
    destination = Path(settings.upload_dir) / stored
    size = 0
    try:
        with destination.open("wb") as out:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB limit")
                out.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return stored, size, str(destination)

@router.post("", response_model=AssessmentOut)
def create_assessment(payload: AssessmentCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = Assessment(**payload.model_dump(), owner_id=user.id)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item

@router.get("", response_model=list[AssessmentOut])
def list_assessments(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.query(Assessment).filter(Assessment.owner_id == user.id).order_by(Assessment.id.desc()).all()

@router.get("/{assessment_id}", response_model=AssessmentOut)
def get_assessment(assessment_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return get_assessment_or_404(db, assessment_id, user)

@router.post("/{assessment_id}/model", response_model=AssessmentOut)
def upload_model(assessment_id: int, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = get_assessment_or_404(db, assessment_id, user)
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(400, "Please upload a .zip file.")
    stored, size, path = save_upload(file, assessment_id, "model")
    inspection = inspect_zip(path, settings.max_zip_files)
    record = Upload(
        assessment_id=assessment_id, upload_kind="model",
        original_filename=Path(file.filename).name[:255], stored_filename=stored,
        content_type=file.content_type or "", size_bytes=size,
        inspection_json=json.dumps(inspection)
    )
    db.add(record)
    item.status = "Model uploaded"
    db.commit()
    db.refresh(item)
    return item

@router.post("/{assessment_id}/datasets/{kind}", response_model=AssessmentOut)
def upload_dataset(assessment_id: int, kind: str, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = get_assessment_or_404(db, assessment_id, user)
    if kind not in ALLOWED_DATASET_KINDS:
        raise HTTPException(400, "Dataset kind must be training, validation or test.")
    if not file.filename or Path(file.filename).suffix.lower() not in {".csv"}:
        raise HTTPException(400, "For this prototype, datasets must be CSV files.")
    stored, size, path = save_upload(file, assessment_id, kind)
    dataset_inspection = inspect_csv(path)
    record = Upload(
        assessment_id=assessment_id, upload_kind=kind,
        original_filename=Path(file.filename).name[:255], stored_filename=stored,
        content_type=file.content_type or "", size_bytes=size,
        inspection_json=json.dumps(dataset_inspection)
    )
    db.add(record)
    db.commit()
    db.refresh(item)
    return item


@router.get("/{assessment_id}/report")
def get_assessment_report(assessment_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = get_assessment_or_404(db, assessment_id, user)
    findings = item.findings or []
    counts = {"pass": 0, "fail": 0, "insufficient_evidence": 0}
    for finding in findings:
        if finding.status in counts:
            counts[finding.status] += 1
    by_function = {}
    for finding in findings:
        by_function.setdefault(finding.function, []).append({
            "id": finding.id, "category": finding.category, "title": finding.title,
            "status": finding.status, "severity": finding.severity,
            "evidence": finding.evidence, "rationale": finding.rationale,
            "source_type": finding.source_type,
        })
    return {
        "assessment_id": item.id, "company_name": item.company_name,
        "model_name": item.model_name, "model_type": item.model_type,
        "intended_use": item.intended_use, "deployment_context": item.deployment_context,
        "status": item.status, "created_at": item.created_at,
        "framework": "NIST AI RMF 1.0", "finding_counts": counts,
        "total_findings": len(findings), "by_function": by_function,
        "uploads": [{"kind": u.upload_kind, "filename": u.original_filename,
                      "size_bytes": u.size_bytes, "inspection": u.inspection}
                     for u in item.uploads],
        "limitations": [
            "This prototype performs limited metadata and intake checks; it does not certify NIST conformity.",
            "A recognized model file extension does not validate model contents, accuracy or behavior.",
            "CSV inspection is structural profiling only; it does not establish data quality, representativeness or fairness.",
            "No model code is executed and no malware scan is performed.",
            "User-provided declarations are not independently verified."
        ]
    }


@router.post("/{assessment_id}/run", response_model=AssessmentOut)
def run_assessment(assessment_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = get_assessment_or_404(db, assessment_id, user)
    if not any(upload.upload_kind == "model" for upload in item.uploads):
        raise HTTPException(400, "Upload a model ZIP before running the assessment.")
    run_preliminary_assessment(db, item)
    db.refresh(item)
    return item

# Adaptive questionnaire and evidence-driven risk assessment endpoints.
# The interviewer uses transparent rule-based branching. It does not claim to
# generate free-form LLM responses or independently verify user declarations.
from ..models import Question, Risk
from ..services.questioning_agent import (
    MAX_FOLLOW_UPS_PER_DOMAIN,
    generate_follow_up_questions,
)
from pydantic import BaseModel, Field

QUESTION_BANK = [
 ("Governance", "Who is accountable for this AI system, and who approves deployment, material changes and retirement?"),
 ("Governance", "Which documented AI policies, review procedures and lifecycle approvals govern this system?"),
 ("Impact", "Who may be affected by this system's outputs, including people who do not directly use it?"),
 ("Deployment", "Where will the system be deployed, who can access it, and in which countries or operational settings?"),
 ("Data", "What are the data sources, collection permissions, retention rules, and known dataset limitations?"),
 ("Fairness", "Which relevant groups were evaluated, what group-wise results were obtained, and how were disparities addressed?"),
 ("Performance", "Which task-specific metrics and acceptance thresholds were set, and what evaluation results demonstrate that they were met?"),
 ("Privacy", "Does the system process personal or sensitive information? Describe the safeguards, lawful basis, access and retention controls."),
 ("Security", "What security testing, dependency scanning, access controls and vulnerability management have been completed?"),
 ("Human oversight", "At which points can a qualified person review, override, pause or stop the system, and how does that work in practice?"),
 ("Safety", "Which foreseeable failure modes, misuse cases and harmful outcomes were tested, and what safeguards address them?"),
 ("Monitoring", "How are performance, data drift, incidents and model changes monitored after deployment?"),
 ("Transparency", "How are affected people told that AI is being used, and what explanations, limitations or appeal routes are available?"),
 ("Incident response", "Who receives AI incident reports, how are incidents escalated, and how can the model be rolled back or withdrawn?"),
]

DOMAIN_FOLLOWUPS = {
 "Governance": "Please identify the responsible role or team, the approval record, and the date or review frequency. If no formal owner or policy exists, describe the interim accountability arrangement.",
 "Impact": "Please name the affected stakeholder groups and describe one realistic benefit and one plausible harm for each high-impact group. How were these impacts identified?",
 "Deployment": "Please specify the deployment environment, user population, geographic scope, and whether outputs directly influence consequential decisions.",
 "Data": "Please provide concrete dataset names or source categories, collection dates, permissions or legal basis, retention periods, and the person responsible for data stewardship.",
 "Fairness": "Please identify the groups and metrics used, provide the measured results or report location, and explain what action is taken if a disparity exceeds your threshold.",
 "Performance": "Please state the evaluation dataset, sample size, metric values, acceptance thresholds, and who reviewed the results. If testing has not happened, give a target date and owner.",
 "Privacy": "Please identify the data types involved, where they are stored, who can access them, retention/deletion controls, and whether a privacy impact review was completed.",
 "Security": "Please list the tests or scans performed, their dates, unresolved findings, severity, and remediation owner. If no testing was performed, explain the reason and planned date.",
 "Human oversight": "Please describe who reviews an output, what information they see, how they can override it, and what happens when they disagree with the model.",
 "Safety": "Please give one tested failure or misuse scenario, the observed result, the mitigation, and any residual risk that remains unresolved.",
 "Monitoring": "Please state the monitored metrics, alert thresholds, review frequency, incident owner, and what action is taken when a threshold is breached.",
 "Transparency": "Please share the user-facing notice or explanation, when it is shown, and how a person can challenge or appeal an output.",
 "Incident response": "Please identify the incident owner, reporting channel, escalation timeframe, rollback decision-maker, and the most recent exercise or test.",
}

VAGUE_MARKERS = (
 "not sure", "don't know", "do not know", "unknown", "not available",
 "not applicable", "n/a", "no idea", "not yet", "not done", "none",
 "no formal", "we haven't", "we have not", "not implemented",
)
RISK_MARKERS = (
 "no testing", "not tested", "no monitoring", "no oversight", "no review",
 "personal data", "sensitive data", "children", "biometric", "health data",
 "financial decision", "automated decision", "production", "public access",
 "security issue", "breach", "bias", "discrimination", "hallucination",
)

class AnswerPayload(BaseModel):
    answer: str = Field(min_length=1, max_length=12000)
    evidence_note: str = Field(default="", max_length=4000)

def _question_payload(rows):
    answered = sum(bool(row.answer and row.answer.strip()) for row in rows)
    evidence_gaps = sum(bool(row.answer and row.answer.strip() and not (row.evidence_note or "").strip()) for row in rows)
    return {
        "total": len(rows),
        "answered": answered,
        "open": len(rows) - answered,
        "follow_ups": sum(row.question.startswith("Follow-up:") for row in rows),
        "evidence_gaps": evidence_gaps,
        "complete": bool(rows) and answered == len(rows),
        "progress_percent": round(answered / len(rows) * 100) if rows else 0,
        "questions": [
            {
                "id": row.id,
                "domain": row.domain,
                "question": row.question,
                "answer": row.answer,
                "evidence_note": row.evidence_note,
                "status": row.status,
                "kind": "follow_up" if row.question.startswith("Follow-up:") else "primary",
                "evidence_missing": bool(row.answer and row.answer.strip() and not (row.evidence_note or "").strip()),
            }
            for row in rows
        ],
    }

def _make_follow_up(row, answer, evidence_note, db, assessment_id):
    # A follow-up is only generated from a primary question. This prevents
    # unbounded chains and keeps the interview finite and reviewable.
    if row.question.startswith("Follow-up:"):
        return None
    existing = db.query(Question).filter(
        Question.assessment_id == assessment_id,
        Question.domain == row.domain,
        Question.question.startswith("Follow-up:")
    ).count()
    if existing:
        return None

    normalized = answer.lower()
    is_vague = len(answer.strip()) < 65 or any(marker in normalized for marker in VAGUE_MARKERS)
    has_risk_signal = any(marker in normalized for marker in RISK_MARKERS)
    lacks_evidence = not (evidence_note or "").strip()
    if not (is_vague or has_risk_signal):
        return None

    prompt = DOMAIN_FOLLOWUPS.get(row.domain, "Please provide a concrete example, the supporting evidence, and the person responsible.")
    if is_vague:
        prompt = "Your response does not yet provide enough detail to assess this area. " + prompt
    elif has_risk_signal:
        prompt = "Your response indicates a potential risk that needs clarification. " + prompt
    if lacks_evidence:
        prompt += " Where possible, identify the supporting document, test result, policy or record and where it can be reviewed."
    return "Follow-up: " + prompt

@router.post("/{assessment_id}/agent/start")
def start_agent(assessment_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = get_assessment_or_404(db, assessment_id, user)
    existing = db.query(Question).filter(Question.assessment_id == assessment_id).count()
    if not existing:
        info = next((u.inspection or {} for u in item.uploads if u.upload_kind == "model"), {})
        model_hint = f"For {item.model_name} ({item.model_type}), intended for {item.intended_use[:240]}: "
        if item.deployment_context:
            model_hint += f"Deployment context: {item.deployment_context[:180]}. "
        for domain, question in QUESTION_BANK:
            if domain == "Security" and not info:
                continue
            db.add(Question(assessment_id=assessment_id, domain=domain, question=model_hint + question))
        db.commit()
    rows = db.query(Question).filter(Question.assessment_id == assessment_id).order_by(Question.id).all()
    summary = _question_payload(rows)
    item.status = "Questionnaire completed" if summary["complete"] else "Questionnaire in progress"
    db.commit()
    return summary

@router.get("/{assessment_id}/agent/questions")
def agent_questions(assessment_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    get_assessment_or_404(db, assessment_id, user)
    rows = db.query(Question).filter(Question.assessment_id == assessment_id).order_by(Question.id).all()
    return _question_payload(rows)

@router.post("/{assessment_id}/agent/questions/{question_id}/answer")
def answer_question(assessment_id: int, question_id: int, payload: AnswerPayload, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = get_assessment_or_404(db, assessment_id, user)
    row = db.query(Question).filter(Question.id == question_id, Question.assessment_id == assessment_id).first()
    if not row:
        raise HTTPException(404, "Question not found")
    row.answer = payload.answer.strip()
    row.evidence_note = payload.evidence_note.strip()
    row.status = "answered"
    db.commit()  # Preserve the user's answer even if the external API is unavailable.

    domain_rows = db.query(Question).filter(
        Question.assessment_id == assessment_id, Question.domain == row.domain
    ).order_by(Question.id).all()
    existing_followups = [q for q in domain_rows if q.question.startswith("Follow-up:")]
    remaining_slots = max(0, MAX_FOLLOW_UPS_PER_DOMAIN - len(existing_followups))
    domain_history = [
        {"question": q.question, "answer": q.answer or "", "evidence_note": q.evidence_note or ""}
        for q in domain_rows if q.answer
    ]
    existing_questions = [q.question.removeprefix("Follow-up: ") for q in domain_rows]

    generated = generate_follow_up_questions(
        assessment=item,
        domain=row.domain,
        current_question=row.question,
        answer=row.answer,
        evidence_note=row.evidence_note,
        domain_history=domain_history,
        existing_questions=existing_questions,
        remaining_slots=remaining_slots,
    )
    agent_mode = "Groq" if generated is not None else "Rule-based fallback"

    if generated is None:
        fallback = _make_follow_up(row, row.answer, row.evidence_note, db, assessment_id)
        generated = [fallback.removeprefix("Follow-up: ")] if fallback else []

    for question_text in generated:
        db.add(Question(
            assessment_id=assessment_id,
            domain=row.domain,
            question="Follow-up: " + question_text,
            status="open",
        ))
    db.commit()

    rows = db.query(Question).filter(Question.assessment_id == assessment_id).order_by(Question.id).all()
    summary = _question_payload(rows)
    item.status = "Questionnaire completed" if summary["complete"] else "Questionnaire in progress"
    db.commit()
    return {
        "saved": True,
        "question_id": row.id,
        "follow_up_added": bool(generated),
        "follow_ups_added": len(generated),
        "question_generation": agent_mode,
        **summary,
    }

@router.get("/{assessment_id}/risks")
def list_risks(assessment_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    get_assessment_or_404(db, assessment_id, user)
    rows = db.query(Risk).filter(Risk.assessment_id == assessment_id).order_by(Risk.inherent_score.desc()).all()
    return [{"id":r.id,"domain":r.domain,"title":r.title,"description":r.description,"likelihood":r.likelihood,"impact":r.impact,"inherent_score":r.inherent_score,"residual_score":r.residual_score,"mitigation":r.mitigation,"status":r.status,"evidence":r.evidence} for r in rows]

@router.post("/{assessment_id}/risks/generate")
def generate_risks(assessment_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = get_assessment_or_404(db, assessment_id, user)
    db.query(Risk).filter(Risk.assessment_id == assessment_id).delete()
    uploads = item.uploads
    model_info = next((u.inspection or {} for u in uploads if u.upload_kind == "model"), {})
    dataset_profiles = [(u.upload_kind, u.inspection or {}) for u in uploads if u.upload_kind in ALLOWED_DATASET_KINDS]
    answers = db.query(Question).filter(Question.assessment_id == assessment_id).all()
    risk_question_domains = {
        "Security": ["Security"],
        "Fairness": ["Fairness"],
        "Privacy": ["Privacy"],
        "Reliability": ["Performance", "Safety"],
        "Data quality": ["Data"],
        "Human oversight": ["Human oversight"],
        "Operational": ["Deployment", "Monitoring", "Incident response"],
        "Societal impact": ["Impact", "Transparency", "Safety"],
    }
    answered = {
        domain: " | ".join(
            f"Response: {q.answer[:700]}" + (f" | Evidence: {q.evidence_note[:500]}" if q.evidence_note else "")
            for q in answers if q.domain in domains and q.answer
        )
        for domain, domains in risk_question_domains.items()
    }
    candidates = [
      ("Security", "Unverified model package and dependency security", "Uploaded artifacts and dependencies have not undergone isolated execution or a complete security scan.", 3, 5, "Run dependency and static analysis scans; evaluate artifacts only in a restricted sandbox."),
      ("Fairness", "Unverified subgroup fairness", "No independently verified subgroup fairness results are available from intake alone.", 3, 5, "Evaluate relevant groups with suitable labels and protected-group data; document limitations."),
      ("Privacy", "Potential personal-data exposure", "Dataset profiling and model metadata cannot establish lawful processing or absence of memorized personal data.", 3, 5, "Review data provenance, minimize sensitive data and conduct privacy testing where appropriate."),
      ("Reliability", "Unverified model performance and robustness", "No controlled model evaluation has been performed by this prototype.", 3, 4, "Run task-specific validation, robustness and calibration tests against documented thresholds."),
      ("Data quality", "Dataset quality and representativeness gaps", "Structural profiling does not establish data quality, representativeness or absence of leakage.", 3, 4, "Assess quality, representativeness, leakage and drift using suitable datasets."),
      ("Human oversight", "Human oversight effectiveness not established", "The existence and effectiveness of human review cannot be inferred from model files.", 2, 5, "Document and test review, override, escalation and stop mechanisms."),
      ("Operational", "Insufficient post-deployment monitoring evidence", "No verified monitoring, incident response or rollback process has been supplied.", 3, 4, "Define monitoring thresholds, incident ownership, rollback and periodic review."),
      ("Societal impact", "Potential downstream harm not fully characterized", "Affected stakeholders and foreseeable misuse require deployment-context assessment.", 2, 5, "Conduct stakeholder impact analysis and assess foreseeable misuse and downstream effects."),
    ]
    for domain,title,desc,lik,impact,mit in candidates:
        answer = answered.get(domain, "")
        if domain == "Data quality" and dataset_profiles:
            desc += " Dataset files were supplied, but only structural checks were run."
        if domain == "Security" and model_info.get("warnings"):
            desc += " Archive inspector warnings: " + "; ".join(model_info.get("warnings", [])[:2])
        score = lik * impact
        db.add(Risk(assessment_id=assessment_id,domain=domain,title=title,description=desc,likelihood=lik,impact=impact,inherent_score=score,residual_score=score,mitigation=mit,evidence=("User declaration: " + answer[:700]) if answer else "No verified evidence supplied; risk retained as an assessment gap."))
    db.commit()
    return db.query(Risk).filter(
        Risk.assessment_id == assessment_id
    ).all()

@router.get("/{assessment_id}/compliance")
def compliance_overview(assessment_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = get_assessment_or_404(db, assessment_id, user)
    answered = db.query(Question).filter(Question.assessment_id==assessment_id, Question.answer!="").count()
    total = db.query(Question).filter(Question.assessment_id==assessment_id).count()
    evidence = len(item.uploads)
    frameworks = [
      {"framework":"NIST AI RMF 1.0","scope":"GOVERN · MAP · MEASURE · MANAGE","status":"Preliminary alignment review","note":"Function-level evidence mapping; not full subcategory coverage."},
      {"framework":"EU AI Act","scope":"Applicability, risk classification and relevant obligations","status":"Applicability not determined","note":"Requires market, territorial scope, intended purpose and legal classification review."},
      {"framework":"ISO/IEC 42001:2023","scope":"AI Management System","status":"Organizational evidence gap review","note":"Model files alone cannot establish an organization's AIMS conformity or certification."},
      {"framework":"India AI Governance Guidelines","scope":"Seven guiding principles","status":"Principle-alignment review","note":"Guidance alignment is distinct from binding legal compliance."},
    ]
    return {"frameworks":frameworks,"evidence_items":evidence,"questions_answered":answered,"questions_total":total,"coverage_note":"No single compliance percentage is calculated. Applicability and evidence sufficiency must be assessed per requirement."}

@router.get("/{assessment_id}/report/export/{fmt}")
def export_report(assessment_id: int, fmt: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from fastapi.responses import StreamingResponse
    from io import BytesIO
    from ..models import Risk
    if fmt not in {"pdf", "docx"}: raise HTTPException(400, "Format must be pdf or docx")
    item = get_assessment_or_404(db, assessment_id, user)
    risks = db.query(Risk).filter(Risk.assessment_id==assessment_id).all()
    questions = db.query(Question).filter(Question.assessment_id==assessment_id).all()
    lines = ["AI GOVERNANCE, RISK AND COMPLIANCE ASSESSMENT", f"Organization: {item.company_name}", f"AI system: {item.model_name}", f"Model type: {item.model_type}", f"Intended use: {item.intended_use}", f"Deployment context: {item.deployment_context or 'Not supplied'}", "", "ASSESSMENT SCOPE", "This report is a preliminary evidence-based assessment aid, not legal advice, certification or an audit opinion.", "", "FRAMEWORKS", "NIST AI RMF 1.0 | EU AI Act | ISO/IEC 42001:2023 | India AI Governance Guidelines", "Framework applicability and requirement-level conformity require human review.", "", "QUESTIONNAIRE EVIDENCE"]
    for q in questions: lines.append(f"[{q.domain}] {q.question}\nAnswer: {q.answer or 'Not answered'}\nEvidence: {q.evidence_note or 'Not supplied'}")
    lines += ["", "RISK REGISTER"]
    for r in risks: lines.append(f"{r.domain}: {r.title}\nLikelihood {r.likelihood}/5 × Impact {r.impact}/5 = {r.inherent_score}/25; Residual: {r.residual_score}/25\n{r.description}\nMitigation: {r.mitigation}\nEvidence: {r.evidence}")
    lines += ["", "TECHNICAL FINDINGS"]
    for f in item.findings: lines.append(f"{f.function} | {f.title} | {f.status} | {f.severity}\nEvidence: {f.evidence}\nRationale: {f.rationale}")
    lines += ["", "LIMITATIONS", "Uploaded model code is not executed. This report does not establish model accuracy, fairness, security, legal compliance or ISO certification. Missing evidence is not a pass. All conclusions require review by qualified personnel."]
    bio = BytesIO()
    if fmt == "docx":
        from docx import Document
        doc=Document(); doc.add_heading(item.model_name + " - AI GRC Assessment",0)
        for line in lines:
            if line in {"ASSESSMENT SCOPE","FRAMEWORKS","QUESTIONNAIRE EVIDENCE","RISK REGISTER","TECHNICAL FINDINGS","LIMITATIONS"}: doc.add_heading(line.title(), level=1)
            elif line: doc.add_paragraph(line)
        doc.save(bio); media="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    else:
        from reportlab.lib.pagesizes import A4
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet
        from xml.sax.saxutils import escape
        styles=getSampleStyleSheet(); story=[]
        for line in lines:
            if not line: story.append(Spacer(1,8)); continue
            style=styles['Heading2'] if line in {"ASSESSMENT SCOPE","FRAMEWORKS","QUESTIONNAIRE EVIDENCE","RISK REGISTER","TECHNICAL FINDINGS","LIMITATIONS"} else styles['BodyText']
            story.append(Paragraph(escape(line).replace("\n","<br/>"),style)); story.append(Spacer(1,5))
        SimpleDocTemplate(bio,pagesize=A4).build(story); media="application/pdf"
    bio.seek(0)
    return StreamingResponse(bio,media_type=media,headers={"Content-Disposition":f'attachment; filename="ai_grc_assessment_{assessment_id}.{fmt}"'})


@router.get("/{assessment_id}/frameworks/{framework_key}/report/export/{fmt}")
def export_framework_report(assessment_id: int, framework_key: str, fmt: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Export a separate preliminary report for one non-NIST framework."""
    from io import BytesIO
    from fastapi.responses import StreamingResponse
    from ..services.framework_reports import FRAMEWORKS, build_framework_report
    if framework_key not in FRAMEWORKS:
        raise HTTPException(404, "Unknown framework report")
    if fmt not in {"pdf", "docx"}:
        raise HTTPException(400, "Format must be pdf or docx")
    item = get_assessment_or_404(db, assessment_id, user)
    questions = db.query(Question).filter(Question.assessment_id == assessment_id).order_by(Question.id).all()
    risks = db.query(Risk).filter(Risk.assessment_id == assessment_id).order_by(Risk.inherent_score.desc()).all()
    report = build_framework_report(framework_key, item, questions, risks, item.uploads)
    sections = [
        ("Assessment overview", [f"Organization: {report['organization']}", f"AI system: {report['system']}", f"Model type: {report['model_type']}", f"Intended use: {report['intended_use'] or 'Not supplied'}", f"Deployment context: {report['deployment_context'] or 'Not supplied'}"]),
        ("Framework assessment areas", [f"{a['title']}\nExpectation: {a['expectation']}\nStatus: {a['status']}\nQuestionnaire domains: {', '.join(a['questionnaire_domains'])}" for a in report['areas']]),
        ("Questionnaire responses and evidence", [f"{r['domain']}\nAnswer: {r['answer']}\nEvidence note: {r['evidence_note']}" for a in report['areas'] for r in a['responses']]),
        ("Risk register", [f"{r['domain']}: {r['title']}\nInherent screening score: {r['score']}/25\n{r['description']}\nMitigation: {r['mitigation']}\nEvidence: {r['evidence']}" for r in report['risk_register']]),
        ("Uploaded evidence inventory", [f"{u['kind']}: {u['filename']}\nInspection metadata: {json.dumps(u['inspection'], ensure_ascii=False)[:2500]}" for u in report['uploads']]),
        ("Scope and limitations", [report['disclaimer'], "Statuses are evidence-tracking labels, not pass/fail conformity decisions. Questionnaire responses are organization-provided declarations. Evidence notes and uploaded files have not been independently authenticated. This prototype does not perform a complete clause-by-clause control assessment, legal analysis, certification audit or independent technical validation."]),
    ]
    bio = __import__('io').BytesIO()
    if fmt == "docx":
        from docx import Document
        doc = Document()
        doc.add_heading(f"{report['framework']} Assessment Report", 0)
        doc.add_paragraph(report['version'])
        doc.add_paragraph(f"Assessment ID: {assessment_id}")
        for heading, paragraphs in sections:
            doc.add_heading(heading, level=1)
            if not paragraphs:
                doc.add_paragraph("No information recorded.")
            for paragraph in paragraphs:
                doc.add_paragraph(paragraph)
        doc.save(bio)
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    else:
        from reportlab.lib.pagesizes import A4
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet
        from xml.sax.saxutils import escape
        styles = getSampleStyleSheet()
        story = [Paragraph(escape(f"{report['framework']} Assessment Report"), styles['Title']), Paragraph(escape(report['version']), styles['Normal']), Paragraph(escape(f"Assessment ID: {assessment_id}"), styles['Normal']), Spacer(1, 12)]
        for heading, paragraphs in sections:
            story.append(Paragraph(escape(heading), styles['Heading1']))
            if not paragraphs:
                paragraphs = ["No information recorded."]
            for paragraph in paragraphs:
                story.append(Paragraph(escape(paragraph).replace("\n", "<br/>"), styles['BodyText']))
                story.append(Spacer(1, 7))
        SimpleDocTemplate(bio, pagesize=A4).build(story)
        media = "application/pdf"
    bio.seek(0)
    filename = f"{framework_key}_assessment_{assessment_id}.{fmt}"
    return StreamingResponse(bio, media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"'})
