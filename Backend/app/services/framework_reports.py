"""High-level, evidence-led framework report content for the prototype.
These mappings are intentionally preliminary and are not a clause-level audit."""

FRAMEWORKS = {
    "eu_ai_act": {
        "name": "EU AI Act",
        "version": "Regulation (EU) 2024/1689",
        "disclaimer": "This is not a legal classification or conformity assessment. Applicability, provider/deployer role, territorial scope, prohibited practices, high-risk classification and applicable obligations must be reviewed by qualified legal/compliance personnel.",
        "areas": [
            ("Applicability and role", "Establish EU territorial scope, provider/deployer/importer/distributor role, intended purpose and value-chain responsibilities.", ["Deployment", "Impact"]),
            ("Risk classification", "Assess prohibited-practice exposure and whether the system falls into a high-risk category or another regulated category.", ["Impact", "Deployment", "Safety"]),
            ("Risk management and data governance", "Document lifecycle risk management, data governance, data quality and bias controls where applicable.", ["Data", "Fairness", "Safety"]),
            ("Technical documentation and record keeping", "Maintain system description, design information, evaluation results, logs and traceable change records as applicable.", ["Governance", "Performance", "Monitoring"]),
            ("Transparency and human oversight", "Assess user-facing information, instructions, human oversight design and ability to intervene where required.", ["Transparency", "Human oversight"]),
            ("Accuracy, robustness and cybersecurity", "Define and evidence appropriate accuracy, robustness, resilience and cybersecurity measures.", ["Performance", "Security", "Safety"]),
            ("Post-market monitoring and incident handling", "Establish monitoring, serious-incident handling, corrective action and escalation processes where applicable.", ["Monitoring", "Incident response"]),
        ],
    },
    "iso_42001": {
        "name": "ISO/IEC 42001:2023",
        "version": "Artificial intelligence management system (AIMS)",
        "disclaimer": "This report is not an ISO/IEC 42001 audit or certification. The standard applies to an organization's AI management system; conformity requires organization-wide evidence, documented processes, internal audit and management review, assessed by competent auditors.",
        "areas": [
            ("Organizational context and scope", "Define internal/external issues, interested parties, AIMS boundaries and relevant AI system lifecycle activities.", ["Governance", "Impact", "Deployment"]),
            ("Leadership and AI policy", "Show leadership commitment, AI policy, assigned responsibilities and accountability.", ["Governance"]),
            ("Planning and AI risk assessment", "Identify AI risks/opportunities, assess impacts, define treatment plans and objectives.", ["Impact", "Safety", "Fairness", "Privacy"]),
            ("Resources and competence", "Demonstrate people, skills, awareness, communication and controlled documented information.", ["Governance", "Human oversight"]),
            ("Operational lifecycle controls", "Control AI design/development, data, verification, validation, deployment and third-party processes.", ["Data", "Performance", "Security", "Deployment"]),
            ("Performance evaluation", "Monitor and measure AIMS performance, evaluate outcomes and conduct internal audits and management reviews.", ["Monitoring", "Performance", "Governance"]),
            ("Improvement and corrective action", "Record nonconformities, incidents, corrective actions and continual improvement.", ["Incident response", "Monitoring"]),
        ],
    },
    "india_guidelines": {
        "name": "India AI Governance Guidelines",
        "version": "India's AI Governance Guidelines (2025)",
        "disclaimer": "This is a high-level alignment review against the guideline principles, not a statutory compliance certificate or legal opinion. Applicability of Indian laws and sector-specific requirements must be assessed separately.",
        "areas": [
            ("Trust", "Provide clear accountability, explainability appropriate to context and confidence in system operation.", ["Governance", "Transparency"]),
            ("People first", "Identify affected people, protect rights and assess impacts on users and non-users.", ["Impact", "Human oversight"]),
            ("Innovation over restraint", "Support responsible innovation with proportionate, context-sensitive safeguards.", ["Governance", "Deployment"]),
            ("Fairness and equity", "Identify bias risks, evaluate relevant groups and address unfair outcomes.", ["Fairness", "Data"]),
            ("Accountability", "Assign ownership, maintain documentation and establish grievance and incident mechanisms.", ["Governance", "Incident response"]),
            ("Understandable by design", "Communicate AI use, limitations and explanations suitable for affected stakeholders.", ["Transparency"]),
            ("Safety, resilience and sustainability", "Address security, robustness, misuse, reliability, monitoring and broader societal effects.", ["Security", "Safety", "Performance", "Monitoring"]),
        ],
    },
}


def build_framework_report(framework_key, assessment, questions, risks, uploads):
    spec = FRAMEWORKS[framework_key]
    by_domain = {q.domain: q for q in questions}
    areas = []
    for title, expectation, domains in spec["areas"]:
        matched = [by_domain[d] for d in domains if d in by_domain]
        answered = [q for q in matched if (q.answer or "").strip()]
        # A response is a declaration, not proof. Never mark a control as passed solely on that basis.
        if not matched or not answered:
            status = "Insufficient evidence"
        elif any(not (q.evidence_note or "").strip() for q in answered):
            status = "Evidence required for verification"
        else:
            status = "Declaration and evidence note supplied; verification pending"
        areas.append({
            "title": title, "expectation": expectation, "status": status,
            "questionnaire_domains": domains,
            "responses": [{"domain": q.domain, "answer": q.answer or "Not answered", "evidence_note": q.evidence_note or "No evidence note supplied"} for q in matched],
        })
    return {
        "framework": spec["name"], "version": spec["version"],
        "organization": assessment.company_name, "system": assessment.model_name,
        "model_type": assessment.model_type, "intended_use": assessment.intended_use,
        "deployment_context": assessment.deployment_context,
        "areas": areas,
        "risk_register": [{"domain":r.domain,"title":r.title,"score":r.inherent_score,"description":r.description,"mitigation":r.mitigation,"evidence":r.evidence} for r in risks],
        "uploads": [{"kind":u.upload_kind,"filename":u.original_filename,"inspection":u.inspection or {}} for u in uploads],
        "disclaimer": spec["disclaimer"],
    }
