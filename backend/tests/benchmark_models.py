"""
tests/benchmark_models.py
=========================
PROJECT ROLE:
  Standalone benchmark script that runs the FULL PresentAI evaluation pipeline
  (17 LLM calls per presentation) against three providers simultaneously and
  determines which model/provider is most cost-effective for the target load:
      10 users/day × 2 presentations/user × 12 slides/presentation = 20 ppts/day

  Providers tested:
    1. Groq          — llama-3.3-70b-versatile          (existing baseline)
    2. NVIDIA NIM    — meta/llama-3.3-70b-instruct      (best balanced NVIDIA LLM)
    3. Cerebras      — gpt-oss-120b                     (ultra-fast inference)
    4. OpenRouter    — openai/gpt-oss-120b:free         (free 120B via OpenRouter)

FEATURE COVERAGE — all 7 LiteLLM features exercised:
  Cost Tracking   : litellm.completion_cost() recorded per call; daily projection computed
  Guardrails      : parse_json_loose() validates every JSON response
  Model Access    : three distinct provider/model combinations tested
  LLM Observability: full results written to logs/benchmark_*.json
  Rate Limiting   : provider rate limits checked against 340-call/day requirement
  Prompt Management: PromptManager loads production YAML templates (same as live server)
  Pass-Through    : benchmark acts as a manual pass-through pipeline test

PIPELINE (17 calls per presentation, mirrors production graph.py order):
  Wave 1  — 1 call   : brief
  Wave 2  — 3 calls  : hod_persona + class_teacher_persona + subject_teacher_persona (parallel)
  Wave 3  — 1 call   : panel_aggregator
  Wave 4  — 12 calls : recommendations per slide (parallel)

HOW TO RUN:
  cd "c:\\AI presentation Evaluator\\presentai-v1\\backend"
  python -m tests.benchmark_models

  Required packages: pip install litellm pyyaml python-dotenv
  API keys must be present in backend/.env:
    GROQ_API_KEY=...
    NVIDIA_API_KEY=...
    CEREBRAS_API_KEY=...

OUTPUT:
  Console — formatted comparison table per provider
  logs/benchmark_YYYYMMDD_HHMMSS.json — machine-readable full results
  logs/benchmark_YYYYMMDD_HHMMSS.md  — human-readable report
"""

# =============================================================================
# 1. ENVIRONMENT BOOTSTRAP
# Must happen before any app imports so .env is loaded and sys.path is correct.
# =============================================================================

import os
import sys
from pathlib import Path

# Resolve the backend/ directory (parent of tests/)
_BACKEND_DIR = Path(__file__).resolve().parent.parent
# Add backend/ to sys.path so "from app.xxx import yyy" works
sys.path.insert(0, str(_BACKEND_DIR))
# Set CWD to backend/ so relative paths in config_loader and PromptManager work
os.chdir(_BACKEND_DIR)

from dotenv import load_dotenv  # pip install python-dotenv (already in requirements)
load_dotenv(_BACKEND_DIR / ".env")

import asyncio
import json
import time
from datetime import datetime, timezone

import litellm

litellm.set_verbose = False  # suppress litellm's own noisy logging

# App imports (after sys.path + CWD are fixed)
from app.llm.prompts.manager import PromptManager
from app.llm.guardrails import parse_json_loose
from app.services.brief import _format_slides
from app.services.agents.personas import _build_user_message


# =============================================================================
# 2. PROVIDER CONFIGURATIONS
# Each entry defines how to call one provider via LiteLLM.
# =============================================================================

PROVIDERS: dict[str, dict] = {
    "groq": {
        "display_name": "Groq",
        "model": "groq/llama-3.3-70b-versatile",
        "api_key_env": "GROQ_API_KEY",
        "api_base": None,       # LiteLLM knows Groq's endpoint natively
        "description": "Llama 3.3 70B Versatile",
        # Groq free tier: ~14 400 req/day, 6000 TPM for large models.
        # Running >2 concurrent large-prompt calls exhausts the 6 000 TPM limit;
        # limiting to 3 concurrent keeps us within limits across waves.
        "max_concurrent": 3,
        "daily_req_limit": 14400,
        "rpm_limit": 30,
        "extra_kwargs": {},
        "max_tokens_mult": 1,
    },
    "nvidia": {
        "display_name": "NVIDIA NIM",
        # LiteLLM "openai/" prefix + api_base = OpenAI-compatible provider shim.
        # The model string after "openai/" is sent verbatim to NVIDIA's API.
        # Using meta/llama-3.3-70b-instruct — verified accessible with this API key.
        # (nvidia/llama-3.1-nemotron-70b-instruct requires separate model entitlement.)
        "model": "openai/meta/llama-3.3-70b-instruct",
        "api_key_env": "NVIDIA_API_KEY",
        "api_base": "https://integrate.api.nvidia.com/v1",
        "description": "Llama 3.3 70B Instruct (via NVIDIA NIM)",
        "max_concurrent": 5,    # NVIDIA handles high concurrency well
        # NVIDIA free tier; conservative estimate
        "daily_req_limit": 1000,
        "rpm_limit": 60,
        "extra_kwargs": {},
        "max_tokens_mult": 1,   # no adjustment needed
    },
    "cerebras": {
        "display_name": "Cerebras",
        # gpt-oss-120b is a REASONING model — it uses internal thinking tokens
        # before producing the answer. We multiply max_tokens by 3 to leave room
        # for both thinking (invisible) and the actual response. reasoning_effort="low"
        # reduces the thinking budget so the model reaches the answer faster.
        "model": "cerebras/gpt-oss-120b",
        "api_key_env": "CEREBRAS_API_KEY",
        "api_base": None,
        "description": "GPT-OSS 120B reasoning model (Cerebras wafer-scale)",
        "max_concurrent": 4,    # Cerebras RPM limit: ~30 req/min; 4 concurrent is safe
        # Cerebras free tier; conservative estimate
        "daily_req_limit": 1000,
        "rpm_limit": 30,
        # reasoning_effort="low" reduces thinking overhead; max_tokens_mult=3 ensures
        # there are tokens left for the actual response after internal reasoning completes.
        "extra_kwargs": {"reasoning_effort": "low"},
        "max_tokens_mult": 3,
    },
    "gemini": {
        "display_name": "Google Gemini",
        # gemini-2.0-flash: Google's fastest and cheapest capable model.
        # Free tier on Google AI Studio: 15 RPM, 1M TPM/day.
        # Excellent native JSON mode support via response_mime_type.
        # LiteLLM supports gemini/ prefix natively with GEMINI_API_KEY.
        "model": "gemini/gemini-2.0-flash",
        "api_key_env": "GEMINI_API_KEY",
        "api_base": None,
        "description": "Gemini 2.0 Flash (Google AI Studio free tier)",
        "max_concurrent": 5,    # free tier: 15 RPM; 5 concurrent is safe
        "daily_req_limit": 1500,
        "rpm_limit": 15,
        "extra_kwargs": {},
        "max_tokens_mult": 1,
    },
    "openrouter": {
        "display_name": "OpenRouter",
        # openai/gpt-oss-120b:free — OpenAI open-source 120B model served via OpenRouter.
        # Verified working in connectivity tests. 131K context, free tier.
        # Fallback candidate: meta-llama/llama-3.3-70b-instruct:free (sometimes overloaded).
        # LiteLLM openrouter/ prefix uses OPENROUTER_API_KEY env var automatically.
        "model": "openrouter/openai/gpt-oss-120b:free",
        "api_key_env": "OPENROUTER_API_KEY",
        "api_base": None,
        "description": "GPT-OSS 120B free (via OpenRouter)",
        # Free tier: 20 req/min, 200 req/day per model on free tier
        "max_concurrent": 3,
        "daily_req_limit": 200,
        "rpm_limit": 20,
        "extra_kwargs": {},
        "max_tokens_mult": 1,
    },
}


# =============================================================================
# 3. BENCHMARK TARGET
# =============================================================================

BENCHMARK_CONFIG = {
    "users_per_day": 10,
    "presentations_per_user": 2,        # 2 uploads per user per day
    "slides_per_presentation": 12,      # middle of the 10-15 slide range
    "personas": ["hod", "class_teacher", "subject_teacher"],
    # 1 brief + 3 personas + 1 panel + 12 recommendations = 17 calls per presentation
    "calls_per_presentation": 17,
}

_TOTAL_PPTS = BENCHMARK_CONFIG["users_per_day"] * BENCHMARK_CONFIG["presentations_per_user"]
_TOTAL_DAILY_CALLS = _TOTAL_PPTS * BENCHMARK_CONFIG["calls_per_presentation"]


# =============================================================================
# 4. MOCK PRESENTATION DATA
# 12-slide "Machine Learning in Healthcare" — CS/IT student presentation.
# Using FIXED inputs across all providers so token counts are directly comparable.
# =============================================================================

MOCK_SLIDES = [
    {
        "slide_number": 1,
        "title": "Introduction to Machine Learning in Healthcare",
        "content": [
            "AI and ML are transforming modern medicine at an unprecedented pace",
            "Applications: diagnostics, drug discovery, patient monitoring, genomics",
            "Global AI-in-healthcare market: $45.2 B (2023) → projected $208 B by 2030",
            "Key enablers: electronic health records, medical imaging, wearable sensors",
        ],
    },
    {
        "slide_number": 2,
        "title": "Types of Healthcare Data",
        "content": [
            "Structured: lab results, vital signs, medication records, billing codes",
            "Unstructured: clinical notes, radiology reports, discharge summaries",
            "Imaging: X-rays, CT, MRI, ultrasound, whole-slide pathology images",
            "Genomic: DNA sequences, RNA expression profiles, GWAS data",
            "Wearable: continuous heart rate, SpO2, accelerometry, CGM glucose",
        ],
    },
    {
        "slide_number": 3,
        "title": "Core ML Paradigms in Medicine",
        "content": [
            "Supervised: classification (disease/healthy), regression (risk scores)",
            "Unsupervised: patient clustering, anomaly detection, topic modelling",
            "Semi-supervised: leverages large unlabelled EHR corpora",
            "Reinforcement learning: adaptive treatment / dosing protocols",
            "Transfer learning: ImageNet-pretrained CNNs adapted to radiology",
        ],
    },
    {
        "slide_number": 4,
        "title": "Medical Image Analysis with Deep Learning",
        "content": [
            "CNNs achieve radiologist-level accuracy in diabetic retinopathy screening",
            "U-Net: gold standard segmentation architecture for tumour delineation",
            "FDA-approved tools: IDx-DR (retinal), Viz.ai (stroke), Paige (pathology)",
            "Challenge: domain shift between hospitals and imaging device makes generalisation hard",
        ],
    },
    {
        "slide_number": 5,
        "title": "NLP for Clinical Documentation",
        "content": [
            "Named entity recognition: diagnoses, medications, procedures from free text",
            "Clinical BERT pre-trained on MIMIC-III + PubMed — outperforms BioBERT on NER",
            "Use cases: ICD-10 coding automation, adverse event signal detection",
            "Core challenge: negation handling (e.g. 'no fever' must not flag fever)",
        ],
    },
    {
        "slide_number": 6,
        "title": "Predictive Analytics — Early Warning Systems",
        "content": [
            "Sepsis prediction: 6-hour advance warning reduces ICU mortality by ~20%",
            "30-day readmission: ML models outperform LACE score (AUC 0.78 vs 0.68)",
            "ICU deterioration: Modified Early Warning Score (MEWS) enhanced with ML",
            "Interpretability critical for adoption: SHAP values explain individual predictions",
        ],
    },
    {
        "slide_number": 7,
        "title": "AI in Drug Discovery",
        "content": [
            "AlphaFold 2: solved protein folding — 200 M+ structures in public database",
            "Generative models (VAE, diffusion): design novel molecules with target properties",
            "Drug repurposing: GNN identifies existing drugs for new disease indications",
            "Timeline: traditional 12-15 yr pipeline → ML-assisted 4-6 yr potential",
        ],
    },
    {
        "slide_number": 8,
        "title": "Privacy, Security, and HIPAA Compliance",
        "content": [
            "HIPAA defines 18 PHI identifiers — all must be removed before ML training",
            "Differential privacy: calibrated Gaussian/Laplace noise protects individuals",
            "Synthetic data (GANs, VAEs): privacy-preserving augmentation of rare cases",
            "Healthcare breaches cost $10.9 M on average (IBM Cost of a Data Breach 2023)",
        ],
    },
    {
        "slide_number": 9,
        "title": "Federated Learning in Healthcare",
        "content": [
            "Train across hospitals without sharing raw patient data — only model weights shared",
            "Google Health + 20 hospitals: FL for retinopathy matched centralised performance",
            "Challenges: non-IID data distributions, communication overhead, Byzantine attacks",
            "NVIDIA FLARE: open-source federated learning framework built for healthcare",
        ],
    },
    {
        "slide_number": 10,
        "title": "Real-World Deployments and Case Studies",
        "content": [
            "DeepMind: AKI detection 48 hours before clinical signs — deployed in NHS",
            "PathAI: pathology slide analysis for AstraZeneca Phase III oncology trials",
            "Mayo Clinic: ECG model predicts age/gender → flags cardiac risk stratification",
            "Lesson: test-set AUC does not equal clinical deployment performance",
        ],
    },
    {
        "slide_number": 11,
        "title": "Ethical Considerations and Algorithmic Bias",
        "content": [
            "Obermeyer 2019: commercial risk algorithm underestimated Black patient needs",
            "Root cause: cost used as health proxy — historical inequity encoded into model",
            "Right to explanation: clinical AI decisions must be interpretable to clinicians",
            "FDA AI/ML SaMD framework + EU AI Act: evolving regulatory landscape",
        ],
    },
    {
        "slide_number": 12,
        "title": "Future Directions and Conclusion",
        "content": [
            "Foundation models: GPT-4/Med-PaLM 2 level reasoning for clinical Q&A",
            "Multimodal AI: fusing imaging + genomics + EHR + wearable data streams",
            "Human-AI collaboration: AI as second opinion, not clinical replacement",
            "Call to action: interdisciplinary teams — clinicians, data scientists, ethicists",
        ],
    },
]

MOCK_TRANSCRIPTS = [
    {
        "slide_number": 1,
        "transcript_text": (
            "Good morning everyone. Today I am presenting on Machine Learning in Healthcare, "
            "a field that is fundamentally changing how we diagnose and treat patients. Machine "
            "learning enables computers to learn patterns from large datasets without being "
            "explicitly programmed. In healthcare, we see this applied across the entire spectrum "
            "from early diagnosis to drug discovery. The market is projected to reach 208 billion "
            "dollars by 2030, which reflects just how significant this transformation is."
        ),
        "duration_seconds": 48.0,
    },
    {
        "slide_number": 2,
        "transcript_text": (
            "Healthcare data comes in many forms. Structured data like lab results are easy for "
            "machines to process directly. Unstructured data like clinical notes require natural "
            "language processing. Medical imaging including X-rays and MRI scans is a huge area "
            "where deep learning excels. And increasingly we see genomic and wearable data as "
            "important input modalities for machine learning models."
        ),
        "duration_seconds": 41.0,
    },
    {
        "slide_number": 3,
        "transcript_text": (
            "There are several core learning paradigms. Supervised learning trains on labelled "
            "examples, for example classifying whether a patient has a disease. Unsupervised "
            "learning finds patterns without labels, useful for patient clustering. Reinforcement "
            "learning optimises sequential decisions like treatment dosing. Transfer learning is "
            "really powerful in radiology where we adapt models pre-trained on natural images."
        ),
        "duration_seconds": 52.0,
    },
    {
        "slide_number": 4,
        "transcript_text": (
            "Deep learning has been very successful for medical imaging. CNNs have reached "
            "radiologist-level performance in detecting diabetic retinopathy. U-Net is the "
            "go-to architecture for segmenting tumours from healthy tissue. There are now "
            "FDA-cleared AI tools being used in clinics today. One key challenge is domain "
            "shift — a model trained at one hospital may perform poorly at another due to "
            "differences in scanner hardware and imaging protocols."
        ),
        "duration_seconds": 45.0,
    },
    {
        "slide_number": 5,
        "transcript_text": (
            "NLP extracts structured information from unstructured clinical text. Named entity "
            "recognition identifies diagnoses, drugs, and procedures in doctors' notes. "
            "Clinical BERT was pre-trained on MIMIC-III patient records and PubMed papers. "
            "One tricky challenge is handling medical negation — when a doctor writes 'no "
            "fever', the model must understand the patient does not have a fever."
        ),
        "duration_seconds": 43.0,
    },
    {
        "slide_number": 6,
        "transcript_text": (
            "Predictive analytics may be the most directly impactful application. Being able "
            "to predict sepsis six hours in advance allows early intervention and has been "
            "shown to reduce mortality by around 20 percent. Readmission prediction helps "
            "discharge planning. An important insight is that interpretability is critical "
            "for clinical adoption — clinicians will not trust a black-box prediction without "
            "an explanation of the key contributing factors."
        ),
        "duration_seconds": 50.0,
    },
    {
        "slide_number": 7,
        "transcript_text": (
            "AI is revolutionising drug discovery. AlphaFold 2 from DeepMind solved the "
            "50-year-old protein folding problem and the resulting database has over 200 million "
            "structures. Generative models can now design novel molecules with desired binding "
            "properties. The potential to cut the drug development timeline from 12-15 years "
            "down to 4-6 years would have enormous patient impact."
        ),
        "duration_seconds": 47.0,
    },
    {
        "slide_number": 8,
        "transcript_text": (
            "Privacy and compliance are critical. HIPAA requires de-identification of 18 "
            "categories of protected health information before using patient data for "
            "research or model training. Differential privacy adds mathematical noise to "
            "protect individual records while preserving statistical utility. Synthetic data "
            "generation using GANs can augment rare disease datasets without privacy risk. "
            "Healthcare data breaches average nearly 11 million dollars per incident."
        ),
        "duration_seconds": 53.0,
    },
    {
        "slide_number": 9,
        "transcript_text": (
            "Federated learning allows training models across multiple hospitals without any "
            "institution sharing its raw patient data. Each site trains locally and only "
            "model weight updates are aggregated centrally. Google Health demonstrated this "
            "with 20 hospitals for diabetic retinopathy and matched centralised performance. "
            "NVIDIA's FLARE framework makes this practical for healthcare deployments."
        ),
        "duration_seconds": 51.0,
    },
    {
        "slide_number": 10,
        "transcript_text": (
            "Looking at real deployments — DeepMind built a system detecting acute kidney "
            "injury 48 hours before clinical signs, now deployed in the NHS. PathAI is "
            "supporting AstraZeneca oncology trials with pathology slide analysis. Mayo "
            "Clinic has a cardiology model using ECG alone. The universal lesson is that "
            "good test-set performance does not guarantee real-world clinical success."
        ),
        "duration_seconds": 55.0,
    },
    {
        "slide_number": 11,
        "transcript_text": (
            "Bias and ethics are important. A landmark 2019 study showed a widely-used "
            "commercial risk algorithm systematically underestimated health needs of Black "
            "patients because it used past healthcare costs as a proxy — encoding historical "
            "inequity into the model. Regulation is evolving with the FDA's SaMD framework "
            "and the EU AI Act, but the field needs interdisciplinary collaboration."
        ),
        "duration_seconds": 57.0,
    },
    {
        "slide_number": 12,
        "transcript_text": (
            "Looking to the future, foundation models like GPT-4 and Med-PaLM 2 show "
            "impressive clinical reasoning. Multimodal AI combining imaging, genomics, and "
            "continuous wearable data holds enormous promise. The key message is that AI "
            "should augment human clinical judgement, not replace doctors. Success requires "
            "interdisciplinary teams of clinicians, data scientists, and ethicists working "
            "together from the start. Thank you — I am happy to take questions."
        ),
        "duration_seconds": 60.0,
    },
]

# Fixed brief text used for persona evaluation inputs so that all three providers
# receive IDENTICAL persona prompts and token counts are directly comparable.
MOCK_BRIEF_TEXT = (
    "Topic: Machine Learning in Healthcare — a 12-slide intermediate-to-graduate-level "
    "presentation targeting CS/IT students and faculty. The talk covers core ML paradigms "
    "(supervised, unsupervised, semi-supervised, RL, transfer learning), CNNs for medical "
    "image segmentation (U-Net, IDx-DR, Viz.ai), clinical NLP with BERT variants for "
    "named entity recognition and ICD-10 coding, predictive analytics (sepsis 6-hour "
    "warning, 30-day readmission), drug discovery with AlphaFold 2 and generative "
    "molecular design, HIPAA and differential privacy, federated learning (Google Health "
    "+ NVIDIA FLARE), and real-world deployments (DeepMind AKI, PathAI, Mayo Clinic ECG). "
    "Ethical bias (Obermeyer 2019 algorithm study) and regulatory landscape (FDA SaMD, "
    "EU AI Act) close the main content. Future directions cover foundation models and "
    "multimodal AI. Notable gaps: no cost-benefit analysis for clinical deployment, "
    "limited discussion of data collection and labelling challenges, ethics section "
    "is surface-level."
)

# Fixed mock persona reports used as panel aggregator input.
# These are representative of what a real persona evaluation produces for 12 slides.
# All three providers receive identical panel input for a fair token comparison.
MOCK_PERSONA_REPORTS = {
    "hod": {
        "persona": "hod",
        "presentation_overview": (
            "A technically competent survey of ML in healthcare covering all major application "
            "areas. The student demonstrates good breadth of knowledge and relevant citations "
            "but lacks institutional and interdisciplinary framing expected at department level."
        ),
        "slide_evaluations": [
            {"slide_number": n, "scores": {"content_quality": 7, "clarity": 6, "delivery": 7, "technical_depth": 8 - (n % 3)},
             "strengths": ["Good factual accuracy", "Clear structure"],
             "weaknesses": ["Lacks institutional context", "No research roadmap mentioned"]}
            for n in range(1, 13)
        ],
        "overall_scores": {"content_quality": 7.2, "clarity": 6.5, "delivery": 6.8, "technical_depth": 7.5},
        "summary": "Solid survey presentation. Needs deeper engagement with research implications.",
        "critical_improvement": "Add a research-gap analysis that positions these techniques relative to current departmental or national research priorities.",
    },
    "class_teacher": {
        "persona": "class_teacher",
        "presentation_overview": (
            "A well-organised presentation that covers the curriculum topics competently. "
            "The student's narration was generally clear but tended to read directly from "
            "the slides rather than expanding on the concepts with examples or analogies."
        ),
        "slide_evaluations": [
            {"slide_number": n, "scores": {"content_quality": 6, "clarity": 7, "delivery": 5, "engagement": 5 + (n % 3)},
             "strengths": ["Accurate content", "Logical slide order"],
             "weaknesses": ["Reads from slides rather than explaining", "No real-world examples given verbally"]}
            for n in range(1, 13)
        ],
        "overall_scores": {"content_quality": 6.5, "clarity": 7.0, "delivery": 5.5, "engagement": 6.0},
        "summary": "Good baseline understanding. Presentation delivery needs significant improvement.",
        "critical_improvement": "Practice explaining each concept in your own words with a concrete patient-facing example rather than reciting bullet points.",
    },
    "subject_teacher": {
        "persona": "subject_teacher",
        "presentation_overview": (
            "The technical content is largely accurate with appropriate citations. However, "
            "several claims lack quantitative evidence (e.g. the 20% sepsis mortality claim "
            "is presented without citing the source study). The student does not engage with "
            "known limitations of the methods discussed."
        ),
        "slide_evaluations": [
            {"slide_number": n, "scores": {"technical_accuracy": 8, "depth": 6, "critical_thinking": 5, "citations": 6 - (n % 2)},
             "strengths": ["Technically sound", "Good range of methods covered"],
             "weaknesses": ["Claims need citation", "No discussion of method limitations"]}
            for n in range(1, 13)
        ],
        "overall_scores": {"technical_accuracy": 7.8, "depth": 6.2, "critical_thinking": 5.0, "citations": 5.5},
        "summary": "Strong technical foundation but lacks critical depth and rigorous citation practice.",
        "critical_improvement": "Every empirical claim must cite the primary study. Add a 'Limitations' sub-section to at least three slides.",
    },
}

# Fixed per-slide weaknesses used for recommendation generation inputs.
# Using the same weaknesses for all providers ensures consistent input token counts.
MOCK_WEAKNESSES: dict[int, dict[str, list[str]]] = {
    1:  {"hod": ["No mention of interdisciplinary teams driving AI adoption"],
         "class_teacher": ["Market figures presented without explaining their relevance to students"],
         "subject_teacher": ["$208 B projection needs source citation"]},
    2:  {"hod": ["No mention of data governance or access challenges"],
         "class_teacher": ["Wearable data should include an everyday example like Apple Watch ECG"],
         "subject_teacher": ["GWAS data listed without explaining acronym or significance"]},
    3:  {"hod": ["Transfer learning slide needs to discuss domain adaptation failure cases"],
         "class_teacher": ["Paradigm names used without a simple one-line definition"],
         "subject_teacher": ["Semi-supervised claim about EHR corpora needs a citation"]},
    4:  {"hod": ["No mention of regulatory pathway for FDA clearance vs. approval"],
         "class_teacher": ["Domain shift term introduced without explanation"],
         "subject_teacher": ["U-Net citation missing; need 'Ronneberger 2015' reference"]},
    5:  {"hod": ["ICD-10 automation has financial and compliance implications — not mentioned"],
         "class_teacher": ["Negation example is good but 'no fever' example should be expanded"],
         "subject_teacher": ["Clinical BERT accuracy comparison to BioBERT needs quantitative evidence"]},
    6:  {"hod": ["No mention of how these tools integrate into clinical workflows"],
         "class_teacher": ["MEWS acronym not expanded"],
         "subject_teacher": ["20% mortality reduction claim — cite the source study explicitly"]},
    7:  {"hod": ["Drug repurposing has direct industry partnership implications — not addressed"],
         "class_teacher": ["AlphaFold result is impressive but student didn't explain WHY protein folding matters"],
         "subject_teacher": ["GNN for repurposing needs a concrete example (e.g. Baricitinib + COVID)"]},
    8:  {"hod": ["No discussion of institutional data governance frameworks like GDPR"],
         "class_teacher": ["Differential privacy concept needs a simple analogy"],
         "subject_teacher": ["IBM 2023 statistic needs full citation; 'breaches' scope is unclear"]},
    9:  {"hod": ["Non-IID data problem in federated learning deserves more attention at institutional level"],
         "class_teacher": ["Byzantine attacks term is too advanced without explanation; simplify or remove"],
         "subject_teacher": ["FLARE should be cited with a DOI/paper reference not just the product name"]},
    10: {"hod": ["No lessons-learned framing for how institutions should evaluate AI tools"],
          "class_teacher": ["'test-set AUC ≠ clinical performance' is the key takeaway but student rushed through it"],
          "subject_teacher": ["PathAI claim about AstraZeneca trials needs a citation or data point"]},
    11: {"hod": ["Regulatory landscape slide needs to mention institutional review board (IRB) implications"],
          "class_teacher": ["Obermeyer study result presented without explaining the societal implications"],
          "subject_teacher": ["EU AI Act risk categories for medical AI not mentioned — critical omission"]},
    12: {"hod": ["No concrete next steps or open research questions for students to pursue"],
          "class_teacher": ["Conclusion slide is too brief — no summary of what was covered"],
          "subject_teacher": ["Foundation model claims (GPT-4, Med-PaLM 2) need publication citations"]},
}


# =============================================================================
# 5. CORE CALL FUNCTION
# =============================================================================

def _make_error_result(
    provider_key: str,
    task: str,
    error_msg: str,
    latency_ms: float = 0.0,
) -> dict:
    """
    Builds a standardised failure result dict.
    Used when an API call fails or an API key is missing.

    Args:
        provider_key: key into PROVIDERS dict
        task:         name of the pipeline task that failed
        error_msg:    human-readable error description
        latency_ms:   how long the call ran before failing

    Returns:
        Result dict with success=False and all numeric fields zeroed
    """
    prov = PROVIDERS[provider_key]
    return {
        "provider": provider_key,
        "model": prov["model"],
        "task": task,
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
        "cost_usd": 0.0,
        "latency_ms": round(latency_ms, 1),
        "success": False,
        "json_valid": None,
        "error": error_msg,
        "content": "",
    }


async def call_llm(
    provider_key: str,
    task: str,
    messages: list[dict],
    max_tokens: int,
    temperature: float,
    expect_json: bool,
) -> dict:
    """
    Makes one LiteLLM API call and records the outcome.

    This is the lowest-level benchmark function. It bypasses the production
    LLMClient (which has rate limiting and guardrails) so we measure raw
    provider latency and cost without app-layer overhead.

    Cost Tracking feature: litellm.completion_cost() is called on the response.
    Guardrails feature: parse_json_loose() validates JSON output.
    Model Access feature: provider_key selects the model/endpoint to test.

    Flow:
      1. Look up provider config (model string, api_key, api_base)
      2. Call litellm.acompletion() with response_format=json if expect_json
      3. If response_format fails (provider doesn't support it), retry without it
      4. Extract usage tokens and calculate cost
      5. Validate JSON if expected
      6. Return structured result dict

    Args:
        provider_key: key into PROVIDERS dict (e.g. "groq", "nvidia", "cerebras")
        task:         pipeline task name for labelling (e.g. "brief", "hod_persona")
        messages:     list of {role, content} dicts — built by PromptManager
        max_tokens:   max completion tokens from the YAML template
        temperature:  sampling temperature from the YAML template
        expect_json:  if True, request JSON output and validate the response

    Returns:
        Result dict with keys: provider, model, task, input_tokens, output_tokens,
        total_tokens, cost_usd, latency_ms, success, json_valid, error, content
    """
    prov = PROVIDERS[provider_key]
    model = prov["model"]
    api_key = os.environ.get(prov["api_key_env"], "")
    api_base = prov.get("api_base")

    if not api_key:
        return _make_error_result(provider_key, task, f"Missing env var: {prov['api_key_env']}")

    # Apply per-provider max_tokens multiplier (Cerebras reasoning model needs 3x to
    # accommodate internal thinking tokens before the actual JSON answer is produced)
    effective_max_tokens = max_tokens * prov.get("max_tokens_mult", 1)

    call_kwargs: dict = {
        "model": model,
        "messages": messages,
        "max_tokens": effective_max_tokens,
        "temperature": temperature,
        "api_key": api_key,
    }
    if api_base:
        call_kwargs["api_base"] = api_base
    if expect_json:
        call_kwargs["response_format"] = {"type": "json_object"}
    # Merge provider-specific extra kwargs (e.g. reasoning_effort for Cerebras)
    extra = prov.get("extra_kwargs", {})
    if extra:
        call_kwargs.update(extra)

    t0 = time.monotonic()
    response = None
    used_json_mode = expect_json
    last_error: str | None = None

    try:
        response = await litellm.acompletion(**call_kwargs)
    except Exception as exc:
        err_str = str(exc).lower()
        # If the provider rejected response_format, retry without it
        if expect_json and ("response_format" in err_str or "json" in err_str or "unsupported" in err_str):
            try:
                fallback_kwargs = {k: v for k, v in call_kwargs.items() if k != "response_format"}
                t0 = time.monotonic()  # reset timer for the clean retry
                response = await litellm.acompletion(**fallback_kwargs)
                used_json_mode = False
            except Exception as exc2:
                return _make_error_result(
                    provider_key, task, str(exc2)[:400],
                    (time.monotonic() - t0) * 1000,
                )
        else:
            return _make_error_result(
                provider_key, task, str(exc)[:400],
                (time.monotonic() - t0) * 1000,
            )

    latency_ms = (time.monotonic() - t0) * 1000

    # Extract token counts from the usage object
    usage = getattr(response, "usage", None)
    input_tokens  = int(getattr(usage, "prompt_tokens",     0) or 0)
    output_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
    total_tokens  = int(getattr(usage, "total_tokens",      0) or 0) or (input_tokens + output_tokens)

    # Cost tracking via LiteLLM's built-in price table
    try:
        cost_usd = float(litellm.completion_cost(completion_response=response))
    except Exception:
        cost_usd = 0.0  # provider not in LiteLLM price table — will show $0

    content = ""
    try:
        content = (response.choices[0].message.content or "").strip()
    except Exception:
        pass

    # Guardrails — validate JSON output
    json_valid: bool | None = None
    if expect_json:
        parsed = parse_json_loose(content)
        json_valid = parsed is not None

    return {
        "provider": provider_key,
        "model": model,
        "task": task,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "cost_usd": round(cost_usd, 8),
        "latency_ms": round(latency_ms, 1),
        "success": True,
        "json_valid": json_valid,
        "json_mode_used": used_json_mode,
        "error": None,
        "content": content,
    }


# =============================================================================
# 6. PROVIDER BENCHMARK (17 calls per presentation)
# =============================================================================

async def benchmark_provider(provider_key: str) -> dict:
    """
    Runs the complete 17-call PresentAI evaluation pipeline for one provider.

    Mirrors the exact production call order from graph.py and recommend.py:
      Wave 1 — 1  call  : brief generation
      Wave 2 — 3  calls : persona evaluations (parallel, same as asyncio.gather in graph.py)
      Wave 3 — 1  call  : panel aggregation
      Wave 4 — 12 calls : slide recommendations (parallel, same as asyncio.gather in recommend.py)

    Prompt Management feature: PromptManager loads production YAML templates so
    token counts reflect EXACTLY what the live server sends.

    Args:
        provider_key: key into PROVIDERS dict

    Returns:
        Dict with keys: provider, wall_time_s, calls (list of 17 result dicts), summary
    """
    pm = PromptManager()
    results: list[dict] = []
    wall_start = time.monotonic()

    prov = PROVIDERS[provider_key]
    prov_name = prov["display_name"]

    # Per-provider concurrency limit: prevents hitting tokens-per-minute limits
    # when multiple large JSON calls fire simultaneously.
    # Groq free tier: 3 concurrent (6000 TPM limit with large prompts)
    # Cerebras: 4 concurrent (30 RPM limit; too many parallel = queue timeouts)
    # NVIDIA: 5 concurrent (generous limits)
    _sem = asyncio.Semaphore(prov.get("max_concurrent", 5))

    async def _limited_call(*args, **kwargs) -> dict:
        """Wraps call_llm with the per-provider semaphore."""
        async with _sem:
            return await call_llm(*args, **kwargs)

    print(f"\n  [{prov_name}] Wave 1/4 - brief...", end=" ", flush=True)

    # ── Wave 1: Brief generation (1 call) ─────────────────────────────────────
    slide_text = _format_slides(MOCK_SLIDES)
    personas_str = ", ".join(BENCHMARK_CONFIG["personas"])
    brief_user_msg = f"Personas selected: {personas_str}\n\nSlide content:\n{slide_text}"

    brief_messages = pm.build_messages("brief", brief_user_msg)
    brief_meta     = pm.get_meta("brief")

    r = await _limited_call(
        provider_key, "brief",
        brief_messages,
        brief_meta["max_tokens"],
        brief_meta["temperature"],
        expect_json=False,
    )
    results.append(r)
    _print_call_summary(r)

    # ── Wave 2: Persona evaluations (3 calls in parallel, semaphore-gated) ───────
    print(f"  [{prov_name}] Wave 2/4 - 3 personas (parallel)...", end=" ", flush=True)

    # Use the fixed MOCK_BRIEF_TEXT so all providers get identical persona inputs
    persona_user_msg = _build_user_message(MOCK_BRIEF_TEXT, MOCK_TRANSCRIPTS, MOCK_SLIDES)

    persona_tasks_map = {
        "hod_persona":             "hod_persona",
        "class_teacher_persona":   "class_teacher_persona",
        "subject_teacher_persona": "subject_teacher_persona",
    }
    persona_coros = []
    for task_name in persona_tasks_map:
        meta     = pm.get_meta(task_name)
        messages = pm.build_messages(task_name, persona_user_msg, custom_instruction="(none)")
        persona_coros.append(_limited_call(
            provider_key, task_name,
            messages,
            meta["max_tokens"],
            meta["temperature"],
            expect_json=True,
        ))

    persona_results = list(await asyncio.gather(*persona_coros))
    results.extend(persona_results)
    ok_count = sum(1 for r in persona_results if r["success"])
    print(f"{ok_count}/3 ok")

    # ── Wave 3: Panel aggregation (1 call) ────────────────────────────────────
    print(f"  [{prov_name}] Wave 3/4 - panel aggregator...", end=" ", flush=True)

    panel_user_msg = (
        "INDIVIDUAL EVALUATOR REPORTS (JSON, keyed by persona):\n\n"
        + json.dumps(MOCK_PERSONA_REPORTS, ensure_ascii=False, indent=2)
        + "\n\nSynthesise a single panel verdict per the schema. Return ONE JSON object only."
    )
    panel_meta     = pm.get_meta("panel_aggregator")
    panel_messages = pm.build_messages("panel_aggregator", panel_user_msg)

    panel_r = await _limited_call(
        provider_key, "panel_aggregator",
        panel_messages,
        panel_meta["max_tokens"],
        panel_meta["temperature"],
        expect_json=True,
    )
    results.append(panel_r)
    _print_call_summary(panel_r)

    # ── Wave 4: Recommendations (12 calls in parallel) ────────────────────────
    print(f"  [{prov_name}] Wave 4/4 - 12 recs (parallel, max {prov.get('max_concurrent',5)} concurrent)...", end=" ", flush=True)

    rec_meta = pm.get_meta("recommendations")
    rec_coros = []
    for slide in MOCK_SLIDES:
        n = slide["slide_number"]
        narration  = next(
            (t["transcript_text"] for t in MOCK_TRANSCRIPTS if t["slide_number"] == n),
            "(no narration recorded)",
        )
        weaknesses = MOCK_WEAKNESSES.get(n, {})
        rec_user_msg = (
            f"SLIDE TITLE: {slide['title']}\n"
            f"CURRENT BULLETS (JSON list):\n{json.dumps(slide['content'], ensure_ascii=False)}\n\n"
            f"STUDENT NARRATION:\n{narration}\n\n"
            f"EVALUATOR WEAKNESSES BY PERSONA (JSON):\n"
            f"{json.dumps(weaknesses, ensure_ascii=False, indent=2)}\n\n"
            f"Produce the annotations JSON for this slide only."
        )
        rec_messages = pm.build_messages("recommendations", rec_user_msg)
        rec_coros.append(_limited_call(
            provider_key, f"rec_s{n:02d}",
            rec_messages,
            rec_meta["max_tokens"],
            rec_meta["temperature"],
            expect_json=True,
        ))

    rec_results = list(await asyncio.gather(*rec_coros))
    results.extend(rec_results)
    ok_recs = sum(1 for r in rec_results if r["success"])
    print(f"{ok_recs}/12 ok")

    wall_time_s = time.monotonic() - wall_start
    summary = _compute_summary(provider_key, results, wall_time_s)

    return {
        "provider": provider_key,
        "provider_info": PROVIDERS[provider_key],
        "wall_time_s": round(wall_time_s, 2),
        "calls": results,
        "summary": summary,
    }


# =============================================================================
# 7. SUMMARY COMPUTATION AND PROJECTIONS
# =============================================================================

def _compute_summary(provider_key: str, results: list[dict], wall_time_s: float) -> dict:
    """
    Computes per-presentation totals and projects to the daily 20-presentation target.

    Rate Limiting feature: compares daily call count against the provider's stated
    rate limits to flag whether the provider can handle the target load.

    Args:
        provider_key: key into PROVIDERS dict
        results:      list of 17 call result dicts from benchmark_provider()
        wall_time_s:  real elapsed time for the full 17-call pipeline

    Returns:
        Summary dict with per-ppt metrics and daily projections
    """
    prov = PROVIDERS[provider_key]

    successful   = [r for r in results if r["success"]]
    failed       = [r for r in results if not r["success"]]
    json_tasks   = [r for r in successful if r["json_valid"] is not None]
    json_invalid = [r for r in json_tasks if not r["json_valid"]]

    input_tokens_total  = sum(r["input_tokens"]  for r in successful)
    output_tokens_total = sum(r["output_tokens"] for r in successful)
    total_tokens_total  = sum(r["total_tokens"]  for r in successful)
    cost_total          = sum(r["cost_usd"]      for r in successful)
    latencies           = [r["latency_ms"] for r in successful]
    avg_latency         = sum(latencies) / len(latencies) if latencies else 0

    # Daily projection for 20 presentations
    scale = _TOTAL_PPTS
    daily_tokens = total_tokens_total * scale
    daily_cost   = cost_total * scale
    daily_calls  = len(results) * scale

    # Can the provider handle this? (naive RPM check; actual limits depend on plan)
    # Approximate: 17 calls over ~wall_time_s seconds; rate = calls/min
    calls_per_minute = (len(results) / wall_time_s * 60) if wall_time_s > 0 else 0
    within_rpm = calls_per_minute <= prov["rpm_limit"] * 0.8  # 80% headroom
    within_daily = daily_calls <= prov["daily_req_limit"]
    viable = len(failed) == 0 and within_daily

    return {
        # Per-presentation
        "total_calls":         len(results),
        "successful_calls":    len(successful),
        "failed_calls":        len(failed),
        "json_invalid_calls":  len(json_invalid),
        "input_tokens":        input_tokens_total,
        "output_tokens":       output_tokens_total,
        "total_tokens":        total_tokens_total,
        "cost_usd_per_ppt":    round(cost_total, 6),
        "wall_time_s":         wall_time_s,
        "avg_call_latency_ms": round(avg_latency, 1),
        # Daily projection
        "daily_ppts":          scale,
        "daily_calls":         daily_calls,
        "daily_tokens":        daily_tokens,
        "daily_cost_usd":      round(daily_cost, 4),
        # Viability
        "within_rpm_limit":    within_rpm,
        "within_daily_limit":  within_daily,
        "viable_for_target":   viable,
        "failed_tasks":        [r["task"] for r in failed],
    }


# =============================================================================
# 8. OUTPUT FORMATTING
# =============================================================================

def _print_call_summary(r: dict) -> None:
    """Prints a one-line status for a completed call (ok or FAIL)."""
    if r["success"]:
        print(f"ok ({r['total_tokens']} tok, ${r['cost_usd']:.6f}, {r['latency_ms']:.0f}ms)")
    else:
        print(f"FAIL — {r['error'][:80]}")


def _print_comparison_table(all_results: list[dict]) -> None:
    """
    Prints a formatted side-by-side comparison of all tested providers.

    Pass-Through feature: this table is the manual equivalent of the /api/llm/costs
    endpoint — showing token counts, costs, and latency for each model combination.
    """
    print("\n" + "=" * 80)
    print(" BENCHMARK RESULTS — PresentAI Multi-Provider Comparison")
    print(f" Target: {BENCHMARK_CONFIG['users_per_day']} users/day × "
          f"{BENCHMARK_CONFIG['presentations_per_user']} ppts/user × "
          f"{BENCHMARK_CONFIG['slides_per_presentation']} slides = "
          f"{_TOTAL_PPTS} presentations/day ({_TOTAL_DAILY_CALLS} LLM calls/day)")
    print("=" * 80)

    # Header
    col = 18
    print(f"\n{'Metric':<34} " + "  ".join(f"{r['provider'].upper():<{col}}" for r in all_results))
    print("-" * (34 + (col + 2) * len(all_results)))

    def row(label: str, values: list) -> None:
        val_str = "  ".join(f"{str(v):<{col}}" for v in values)
        print(f"{label:<34} {val_str}")

    for r in all_results:
        s = r["summary"]
        prov = PROVIDERS[r["provider"]]
        row("Model", [prov["description"]])

    print()
    for r in all_results:
        s = r["summary"]

    labels_keys = [
        ("Total calls / presentation",   "total_calls"),
        ("Successful calls",              "successful_calls"),
        ("Failed calls",                  "failed_calls"),
        ("Input tokens / presentation",   "input_tokens"),
        ("Output tokens / presentation",  "output_tokens"),
        ("Total tokens / presentation",   "total_tokens"),
        ("Cost / presentation",           None),
        ("Wall-clock time (17 calls)",    None),
        ("Avg call latency",              None),
        ("── Daily projections ──────",   None),
        ("Daily presentations",           "daily_ppts"),
        ("Daily LLM calls",               "daily_calls"),
        ("Daily tokens",                  "daily_tokens"),
        ("Daily cost (USD)",              None),
        ("── Viability ──────────────",  None),
        ("All calls succeeded?",          None),
        ("Within daily request limit?",   "within_daily_limit"),
        ("VIABLE for target load?",       "viable_for_target"),
    ]

    for label, key in labels_keys:
        if label.startswith("──"):
            print(f"\n{label}")
            continue
        values = []
        for r in all_results:
            s = r["summary"]
            if key:
                v = s.get(key, "—")
                if isinstance(v, bool):
                    v = "YES ✓" if v else "NO ✗"
                values.append(v)
            elif "Cost / ppt" in label or "Cost / presentation" in label:
                values.append(f"${s['cost_usd_per_ppt']:.6f}")
            elif "Wall-clock" in label:
                values.append(f"{s['wall_time_s']:.1f}s")
            elif "Avg call latency" in label:
                values.append(f"{s['avg_call_latency_ms']:.0f}ms")
            elif "Daily cost" in label:
                values.append(f"${s['daily_cost_usd']:.4f}")
            elif "All calls succeeded" in label:
                v = s["failed_calls"] == 0
                values.append("YES ✓" if v else f"NO ✗ ({s['failed_calls']} failed)")
            else:
                values.append("—")
        row(label, values)

    # Recommendation
    print("\n" + "=" * 80)
    viable = [r for r in all_results if r["summary"]["viable_for_target"]]
    if viable:
        # Rank by daily cost
        best = min(viable, key=lambda r: r["summary"]["daily_cost_usd"])
        prov = PROVIDERS[best["provider"]]
        s = best["summary"]
        print(f"  RECOMMENDATION: {best['provider'].upper()} — {prov['description']}")
        print(f"    Cost: ${s['cost_usd_per_ppt']:.6f}/ppt → ${s['daily_cost_usd']:.4f}/day")
        print(f"    Latency: {s['wall_time_s']:.1f}s per full 17-call pipeline")
        if s["failed_calls"] == 0:
            print(f"    All {s['total_calls']} pipeline tasks completed successfully.")
    else:
        print("  No provider met all viability criteria for the target load.")
        print("  Review 'Failed calls' and 'Daily request limit' rows above.")
    print("=" * 80)

    # Per-provider failed task details
    for r in all_results:
        s = r["summary"]
        if s["failed_tasks"]:
            print(f"\n  [{r['provider']}] Failed tasks: {', '.join(s['failed_tasks'])}")
            for call in r["calls"]:
                if not call["success"]:
                    print(f"    {call['task']}: {call['error'][:120]}")


def _save_results(all_results: list[dict], timestamp: str) -> tuple[str, str]:
    """
    Saves the full benchmark results to JSON and a Markdown report.

    LLM Observability feature: the JSON output mirrors the logs/llm_calls.jsonl
    structure so results can be imported and compared with live call logs.

    Args:
        all_results: list of provider result dicts from benchmark_provider()
        timestamp:   YYYYMMDD_HHMMSS string used in filenames

    Returns:
        Tuple of (json_path, md_path) as strings
    """
    Path("logs").mkdir(exist_ok=True)
    json_path = f"logs/benchmark_{timestamp}.json"
    md_path   = f"logs/benchmark_{timestamp}.md"

    # Save full JSON
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "benchmark_at": datetime.now(timezone.utc).isoformat(),
                "config": BENCHMARK_CONFIG,
                "total_ppts_per_day": _TOTAL_PPTS,
                "total_calls_per_day": _TOTAL_DAILY_CALLS,
                "results": all_results,
            },
            f, indent=2, ensure_ascii=False,
        )

    # Save Markdown report
    lines = [
        "# PresentAI — Model Benchmark Report",
        f"",
        f"**Run at:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}  ",
        f"**Target:** {BENCHMARK_CONFIG['users_per_day']} users/day × "
        f"{BENCHMARK_CONFIG['presentations_per_user']} ppts × "
        f"{BENCHMARK_CONFIG['slides_per_presentation']} slides = "
        f"**{_TOTAL_PPTS} presentations/day** ({_TOTAL_DAILY_CALLS} LLM calls/day)",
        "",
        "## Summary Table",
        "",
        "| Metric | " + " | ".join(r["provider"].upper() for r in all_results) + " |",
        "|--------|" + "|".join("-" * 10 for _ in all_results) + "|",
    ]
    md_rows = [
        ("Model",                  lambda r: PROVIDERS[r["provider"]]["description"]),
        ("Total calls/ppt",        lambda r: str(r["summary"]["total_calls"])),
        ("Successful calls",       lambda r: str(r["summary"]["successful_calls"])),
        ("Input tokens/ppt",       lambda r: f"{r['summary']['input_tokens']:,}"),
        ("Output tokens/ppt",      lambda r: f"{r['summary']['output_tokens']:,}"),
        ("Total tokens/ppt",       lambda r: f"{r['summary']['total_tokens']:,}"),
        ("Cost/ppt (USD)",         lambda r: f"${r['summary']['cost_usd_per_ppt']:.6f}"),
        ("Wall-clock time",        lambda r: f"{r['summary']['wall_time_s']:.1f}s"),
        ("Avg call latency",       lambda r: f"{r['summary']['avg_call_latency_ms']:.0f}ms"),
        ("Daily tokens (20 ppts)", lambda r: f"{r['summary']['daily_tokens']:,}"),
        ("Daily cost (USD)",       lambda r: f"${r['summary']['daily_cost_usd']:.4f}"),
        ("Viable?",                lambda r: "✅ YES" if r["summary"]["viable_for_target"] else "❌ NO"),
    ]
    for label, fn in md_rows:
        row = f"| {label} | " + " | ".join(fn(r) for r in all_results) + " |"
        lines.append(row)

    lines += [
        "",
        "## Recommendation",
        "",
    ]
    viable = [r for r in all_results if r["summary"]["viable_for_target"]]
    if viable:
        best = min(viable, key=lambda r: r["summary"]["daily_cost_usd"])
        prov = PROVIDERS[best["provider"]]
        s = best["summary"]
        lines += [
            f"**{best['provider'].upper()} ({prov['description']})** is the most cost-effective "
            f"provider for the target load.",
            f"- Cost: ${s['cost_usd_per_ppt']:.6f}/ppt → **${s['daily_cost_usd']:.4f}/day** "
            f"for {_TOTAL_PPTS} presentations",
            f"- Pipeline wall-clock time: {s['wall_time_s']:.1f}s for 17 calls",
            f"- All {s['total_calls']} pipeline tasks succeeded",
        ]
    else:
        lines.append("No provider met all viability criteria. Review failed tasks below.")

    lines += [
        "",
        "## Per-Provider Call Detail",
        "",
    ]
    for r in all_results:
        prov = PROVIDERS[r["provider"]]
        lines += [
            f"### {r['provider'].upper()} — {prov['description']}",
            "",
            f"| Task | In Tok | Out Tok | Cost USD | Latency ms | OK? |",
            f"|------|--------|---------|----------|------------|-----|",
        ]
        for call in r["calls"]:
            ok = "✅" if call["success"] else "❌"
            jv = "" if call["json_valid"] is None else (" JSON✓" if call["json_valid"] else " JSON✗")
            lines.append(
                f"| {call['task']:<24} | {call['input_tokens']:>6} | {call['output_tokens']:>7} "
                f"| {call['cost_usd']:.6f} | {call['latency_ms']:>10.0f} | {ok}{jv} |"
            )
        lines.append("")

    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    return json_path, md_path


# =============================================================================
# 9. MAIN ENTRY POINT
# =============================================================================

async def main(providers_filter: list[str] | None = None) -> None:
    """
    Orchestrates the full benchmark: runs all providers (or a filtered subset)
    sequentially to avoid hitting rate limits simultaneously, prints results, saves files.

    Args:
        providers_filter: if given, only run these provider keys (e.g. ["gemini"]).
                          Pass None to run all providers that have API keys set.

    Providers are run one at a time. Within each provider, Wave 2 (personas) and
    Wave 4 (recommendations) use asyncio.gather() + semaphore to run concurrently
    at a controlled level — mirroring production behaviour in graph.py and recommend.py.
    """
    import argparse
    parser = argparse.ArgumentParser(description="PresentAI multi-provider LLM benchmark")
    parser.add_argument(
        "--providers", nargs="*", default=None,
        help="Space-separated provider keys to test (default: all with API keys set). "
             f"Available: {', '.join(PROVIDERS.keys())}"
    )
    args, _ = parser.parse_known_args()
    # CLI arg takes priority; then function arg; then all providers
    active_providers = args.providers or providers_filter or list(PROVIDERS.keys())

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    print("\n" + "=" * 80)
    print(" PresentAI — Multi-Provider LLM Benchmark")
    print(f" Providers: {', '.join(active_providers)}")
    print(f" Pipeline:  {BENCHMARK_CONFIG['calls_per_presentation']} calls "
          f"({BENCHMARK_CONFIG['slides_per_presentation']} slides, "
          f"{len(BENCHMARK_CONFIG['personas'])} personas)")
    print(f" Target:    {_TOTAL_PPTS} presentations/day = {_TOTAL_DAILY_CALLS} LLM calls/day")
    print("=" * 80)

    all_results: list[dict] = []

    for provider_key in active_providers:
        if provider_key not in PROVIDERS:
            print(f"\n  [SKIP] '{provider_key}' is not a known provider. "
                  f"Valid: {', '.join(PROVIDERS.keys())}")
            continue
        prov = PROVIDERS[provider_key]
        api_key = os.environ.get(prov["api_key_env"], "")
        if not api_key:
            print(f"\n  [SKIP] {provider_key.upper()} - {prov['api_key_env']} not set in .env")
            continue

        print(f"\n{'-'*80}")
        print(f"  Running: {provider_key.upper()} - {prov['description']}")
        print(f"  Model:   {prov['model']}")
        print(f"{'-'*80}")

        try:
            result = await benchmark_provider(provider_key)
            all_results.append(result)
            s = result["summary"]
            print(f"  → Done in {s['wall_time_s']:.1f}s | "
                  f"{s['total_tokens']:,} tok | "
                  f"${s['cost_usd_per_ppt']:.6f}/ppt | "
                  f"{s['failed_calls']} failures")
        except Exception as exc:
            print(f"  → PROVIDER FAILED: {exc}")

    if not all_results:
        print("\nNo providers ran — check that API keys are set in backend/.env")
        return

    # Print comparison table
    _print_comparison_table(all_results)

    # Save output files
    json_path, md_path = _save_results(all_results, timestamp)
    print(f"\n  Saved: {json_path}")
    print(f"  Saved: {md_path}\n")


if __name__ == "__main__":
    asyncio.run(main())
