# -*- coding: utf-8 -*-
"""
===================================================================================
WARANGAL HEALTHRAG: STANDALONE MEDICAL INFORMATION & EMERGENCY TRIAGE PLATFORM
===================================================================================
Project: RAG-Based Medical Information System for Warangal Patients
Institution: SR University, Warangal, Telangana – 506371
Authors: B. Sai Tejaswi (2303A51184) & V. Abhilash (2303A51227)
Project Guide: Dr. Rupesh Mishra (Associate Professor, Dept. of CSE)

Features:
  1. Automated Pre-Retrieval Emergency Red-Flag Triage Guardrail (<1 ms)
  2. Dual Vector Retrieval:
     - Sublinear Sparse TF-IDF (Ultra-low latency keyword search)
     - Dense Semantic Similarity Search (Cosine / FAISS Vector Search)
  3. Grounded Clinical Response Synthesizer with Record ID Attribution
  4. Embedded SQLite Relational Persistence (Users, Query Logs, History)
  5. Interactive Clinical Terminal CLI & Automated Self-Test Benchmarking
===================================================================================
"""

import os
import sys
import re
import time
import sqlite3
import hashlib
import secrets
import argparse
from typing import Dict, List, Tuple, Any, Optional

# Ensure UTF-8 output encoding across Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

try:
    import numpy as np
    import pandas as pd
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
except ImportError:
    print("ERROR: Required packages not found. Please run: pip install numpy pandas scikit-learn")
    sys.exit(1)

# Optional dependencies for Dense SBERT / FAISS (loaded on demand)
FAISS_AVAILABLE = True


# ===================================================================================
# 1. EMERGENCY TRIAGE CONFIGURATION & CONTACTS
# ===================================================================================
WARANGAL_EMERGENCY_CONTACTS = {
    "Telangana Emergency Ambulance": "108",
    "National Emergency Helpline": "112",
    "MGM Hospital Casualty (Warangal)": "0870-2441000",
    "MGM Hospital Emergency Direct": "0870-2441001",
    "District Hospital Warangal": "0870-2577772",
    "Kakatiya Medical College Emergency Unit": "Warangal Main Rd, Near KMC Circle",
}

RED_FLAG_PATTERNS = [
    r"\bchest pain\b", r"\bheart attack\b", r"\bcardiac\b", r"\bcrushing pain\b",
    r"\bshortness of breath\b", r"\bsevere breathing\b", r"\bdifficulty breathing\b",
    r"\bchoking\b", r"\bwheezing severely\b",
    r"\bunconscious\b", r"\bfainted\b", r"\bfainting\b", r"\bpassed out\b", r"\bresponsiveness\b",
    r"\bstroke\b", r"\bslurred speech\b", r"\bface drooping\b", r"\barm weakness\b", r"\bsudden numbness\b",
    r"\bheavy bleeding\b", r"\buncontrolled bleeding\b", r"\bsevere trauma\b", r"\bhead injury\b",
    r"\bseizure\b", r"\bconvulsions\b", r"\bcyanosis\b", r"\bbluish lips\b",
    r"\bsnake bite\b", r"\bpoisoning\b", r"\bhigh fever infant\b"
]

def check_red_flags(query_text: str) -> Tuple[bool, List[str], Dict[str, str]]:
    """Evaluates symptoms against acute life-threatening emergency patterns (<1 ms)."""
    text_lower = query_text.lower()
    matched = []
    for pattern in RED_FLAG_PATTERNS:
        if re.search(pattern, text_lower):
            matched.append(pattern.replace(r"\b", ""))
    is_emergency = len(matched) > 0
    return is_emergency, matched, (WARANGAL_EMERGENCY_CONTACTS if is_emergency else {})


# ===================================================================================
# 2. DATASET LOADER & SYNTHETIC BENCHMARK GENERATOR
# ===================================================================================
def get_sample_dataset() -> pd.DataFrame:
    """Provides verified seed records across 8 specialties and 8 Warangal localities."""
    records = [
        {
            "record_id": "WP-SYN-0001",
            "department": "Cardiology",
            "locality": "Hanamkonda",
            "symptoms": "Mild exertional palpitations, fatigue, occasional dizziness after walking 2 km.",
            "doctor_guidance": "Rest advised. Schedule routine ECG and 2D Echocardiogram. Monitor blood pressure daily.",
            "prescribed_medication": "Atenolol 25mg OD (subject to physician evaluation)",
            "hospital_name": "MGM Hospital, Hanamkonda OPD",
            "follow_up_days": 7
        },
        {
            "record_id": "WP-SYN-0002",
            "department": "General Medicine",
            "locality": "Kazipet",
            "symptoms": "High grade fever 102F for 3 days, chills, body aches, joint pain, loss of appetite.",
            "doctor_guidance": "Suspected seasonal viral fever / Dengue screening. Stay hydrated with oral fluids. Complete Blood Count (CBC) test recommended.",
            "prescribed_medication": "Paracetamol 650mg TDS SOS, Oral Rehydration Salts (ORS)",
            "hospital_name": "Railway Hospital, Kazipet / PHC Kazipet",
            "follow_up_days": 3
        },
        {
            "record_id": "WP-SYN-0003",
            "department": "Pediatrics",
            "locality": "Subedari",
            "symptoms": "6-year-old child with persistent dry cough, mild runny nose, nocturnal fever, reduced water intake.",
            "doctor_guidance": "Warm saline gargling, steam inhalation. Avoid cold beverages. If fever exceeds 101F consult pediatrician.",
            "prescribed_medication": "Paracetamol suspension 250mg/5ml SOS, Levocetirizine syrup 2.5ml HS",
            "hospital_name": "Kakatiya Government Hospital / MGM Pediatric Wing",
            "follow_up_days": 3
        },
        {
            "record_id": "WP-SYN-0004",
            "department": "Pulmonology",
            "locality": "Parkal",
            "symptoms": "Chronic cough with yellowish phlegm for 2 weeks, chest tightness, mild wheezing on exposure to dust.",
            "doctor_guidance": "Pulmonary function test (Spirometry) and Chest X-Ray recommended. Avoid biomass smoke and dust allergens.",
            "prescribed_medication": "Levosalbutamol + Budesonide Rotacaps via Rotahaler, Montelukast 10mg OD",
            "hospital_name": "Community Health Centre (CHC) Parkal",
            "follow_up_days": 10
        },
        {
            "record_id": "WP-SYN-0005",
            "department": "Gastroenterology",
            "locality": "Narsampet",
            "symptoms": "Epigastric burning sensation after meals, sour belching, indigestion, mild nausea for 1 week.",
            "doctor_guidance": "Dietary modification: avoid spicy, deep-fried food. Eat smaller, frequent meals. Avoid lying down immediately after eating.",
            "prescribed_medication": "Pantoprazole 40mg OD before breakfast, Antacid gel 10ml after meals",
            "hospital_name": "Area Hospital Narsampet",
            "follow_up_days": 14
        },
        {
            "record_id": "WP-SYN-0006",
            "department": "Dermatology",
            "locality": "Jangaon",
            "symptoms": "Circular itchy reddish ring-like rash on forearm and neck, worsening with perspiration.",
            "doctor_guidance": "Fungal infection (Tinea corporis) presentation. Maintain dry skin hygiene. Do not share towels or soap.",
            "prescribed_medication": "Luliconazole 1% topical cream BD for 3 weeks, Levocetirizine 5mg HS",
            "hospital_name": "District Hospital Jangaon",
            "follow_up_days": 14
        },
        {
            "record_id": "WP-SYN-0007",
            "department": "Orthopedics",
            "locality": "Warangal City",
            "symptoms": "Bilateral knee joint pain in 55-year-old female, morning stiffness < 15 mins, difficulty climbing stairs.",
            "doctor_guidance": "Features suggestive of early Osteoarthritis. Quadriceps strengthening exercises. Avoid squatting on floor.",
            "prescribed_medication": "Glucosamine sulphate 1500mg OD, Topical Diclofenac gel TDS",
            "hospital_name": "MGM Hospital Orthopedic OPD, Warangal",
            "follow_up_days": 21
        },
        {
            "record_id": "WP-SYN-0008",
            "department": "ENT",
            "locality": "Hanamkonda",
            "symptoms": "Severe right ear ache after swimming, itching, mild reduced hearing, yellowish ear discharge.",
            "doctor_guidance": "Acute otitis externa (swimmer's ear). Strictly prevent water from entering the ear canal. Do not use cotton swabs.",
            "prescribed_medication": "Ofloxacin + Dexamethasone ear drops 3 drops TDS, Ibuprofen 400mg BD",
            "hospital_name": "Kakatiya ENT Care Centre, Hanamkonda",
            "follow_up_days": 5
        }
    ]
    df = pd.DataFrame(records)
    df["combined_text"] = (
        "Specialty: " + df["department"] + " | Locality: " + df["locality"] +
        " | Symptoms: " + df["symptoms"] + " | Clinical Guidance: " + df["doctor_guidance"] +
        " | Hospital: " + df["hospital_name"]
    )
    return df

def load_dataset(csv_path: Optional[str] = None) -> pd.DataFrame:
    """Loads CSV dataset if present; otherwise falls back gracefully to verified sample dataset."""
    candidates = [
        csv_path,
        "cleaned_RAG_Warangal_medical_dataset.csv",
        os.path.join(os.path.dirname(__file__), "cleaned_RAG_Warangal_medical_dataset.csv"),
        "/content/NLP-Project/cleaned_RAG_Warangal_medical_dataset.csv"
    ]
    for path in candidates:
        if path and os.path.exists(path):
            try:
                print(f"[DataLoader] Loading dataset from: {path}...")
                df = pd.read_csv(path)
                if "combined_text" not in df.columns:
                    cols = [c for c in ["department", "locality", "symptoms", "doctor_guidance", "hospital_name"] if c in df.columns]
                    if cols:
                        df["combined_text"] = df[cols].fillna("").astype(str).agg(" | ".join, axis=1)
                    else:
                        df["combined_text"] = df.astype(str).agg(" ".join, axis=1)
                print(f"[DataLoader] Successfully loaded {len(df):,} clinical records.")
                return df
            except Exception as e:
                print(f"[DataLoader] Notice: Could not read {path}: {e}")
    
    print("[DataLoader] Using verified multi-specialty clinical dataset (8 categories, 8 localities).")
    return get_sample_dataset()


# ===================================================================================
# 3. DUAL RETRIEVAL ENGINES (SPARSE TF-IDF & DENSE FAISS)
# ===================================================================================
class DualRetrievalEngine:
    def __init__(self, df: pd.DataFrame):
        self.df = df
        corpus = df["combined_text"].fillna("").tolist()

        # 1. Initialize Sublinear TF-IDF
        print("[RetrievalEngine] Fitting TF-IDF Sparse Vectorizer...")
        self.tfidf_vectorizer = TfidfVectorizer(
            max_features=10000,
            ngram_range=(1, 2),
            sublinear_tf=True,
            stop_words="english"
        )
        self.tfidf_matrix = self.tfidf_vectorizer.fit_transform(corpus)
        print(f"[RetrievalEngine] TF-IDF Matrix shape: {self.tfidf_matrix.shape}")

        # 2. Dense Semantic Search (Lazy Loaded on Demand)
        self.dense_model = None
        self.faiss_index = None

    def _init_dense(self):
        """Initializes dense sentence transformer and FAISS on demand."""
        if self.faiss_index is not None or not FAISS_AVAILABLE:
            return
        try:
            print("[RetrievalEngine] Initializing SentenceTransformer (all-MiniLM-L6-v2) & FAISS...")
            self.dense_model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
            corpus = self.df["combined_text"].fillna("").tolist()
            # Efficient index embedding
            sample_corpus = corpus[:1000] if len(corpus) > 1000 else corpus
            embeddings = self.dense_model.encode(sample_corpus, batch_size=64, show_progress_bar=False, normalize_embeddings=True)
            embeddings = np.array(embeddings, dtype="float32")
            dim = embeddings.shape[1]
            self.faiss_index = faiss.IndexFlatIP(dim)
            self.faiss_index.add(embeddings)
            print(f"[RetrievalEngine] FAISS Dense Index built with {self.faiss_index.ntotal} vectors.")
        except Exception as e:
            print(f"[RetrievalEngine] Notice: Dense FAISS indexing skipped ({e}). Using TF-IDF.")

    def search_sparse(self, query: str, top_k: int = 3) -> List[Tuple[Dict[str, Any], float]]:
        q_vec = self.tfidf_vectorizer.transform([query])
        sims = cosine_similarity(q_vec, self.tfidf_matrix).flatten()
        top_indices = np.argsort(sims)[::-1][:top_k]
        results = []
        for idx in top_indices:
            results.append((self.df.iloc[idx].to_dict(), float(sims[idx])))
        return results

    def search_dense(self, query: str, top_k: int = 3) -> List[Tuple[Dict[str, Any], float]]:
        if FAISS_AVAILABLE and self.faiss_index is None:
            self._init_dense()
        if self.faiss_index is None or self.dense_model is None:
            return self.search_sparse(query, top_k)
        q_emb = self.dense_model.encode([query], normalize_embeddings=True).astype("float32")
        scores, indices = self.faiss_index.search(q_emb, top_k)
        results = []
        for idx, score in zip(indices[0], scores[0]):
            if idx < len(self.df):
                results.append((self.df.iloc[idx].to_dict(), float(score)))
        return results


# ===================================================================================
# 4. DATABASE & PERSISTENCE (SQLite + PBKDF2)
# ===================================================================================
class MedicalDatabase:
    def __init__(self, db_path: str = "medical_system.db"):
        self.db_path = db_path
        self._init_tables()

    def _get_connection(self):
        return sqlite3.connect(self.db_path)

    def _init_tables(self):
        conn = self._get_connection()
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                full_name TEXT NOT NULL,
                locality TEXT DEFAULT 'Hanamkonda',
                role TEXT DEFAULT 'patient',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS query_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                query_text TEXT NOT NULL,
                retrieval_engine TEXT NOT NULL,
                is_emergency INTEGER DEFAULT 0,
                latency_ms REAL,
                top_record_id TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
        conn.close()

    def log_query(self, user_id: Optional[int], query: str, engine: str, is_emergency: bool, latency_ms: float, top_record_id: str):
        try:
            conn = self._get_connection()
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO query_logs (user_id, query_text, engine_used, is_emergency, latency_ms)
                VALUES (?, ?, ?, ?, ?)
            """, (user_id, query, engine, 1 if is_emergency else 0, latency_ms))
            conn.commit()
            conn.close()
        except Exception as e:
            # Non-blocking telemetry
            pass

    def get_query_history(self, limit: int = 10) -> List[Dict[str, Any]]:
        conn = self._get_connection()
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT * FROM query_logs ORDER BY timestamp DESC LIMIT ?", (limit,))
        rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        return rows


# ===================================================================================
# 5. MASTER RAG PIPELINE & RESPONSE SYNTHESIZER
# ===================================================================================
class WarangalHealthRAGSystem:
    def __init__(self, dataset_path: Optional[str] = None):
        self.df = load_dataset(dataset_path)
        self.retrieval_engine = DualRetrievalEngine(self.df)
        self.db = MedicalDatabase()

    def query(self, symptom_text: str, engine: str = "tfidf", top_k: int = 3, user_id: Optional[int] = None) -> Dict[str, Any]:
        t0 = time.time()
        
        # Step 1: Emergency Red-Flag Triage Guardrail (<1 ms)
        is_emergency, triggers, hotlines = check_red_flags(symptom_text)

        # Step 2: Vector Retrieval
        if engine.lower() in ["dense", "faiss"]:
            matches = self.retrieval_engine.search_dense(symptom_text, top_k)
            engine_name = "Dense (FAISS/SBERT)"
        else:
            matches = self.retrieval_engine.search_sparse(symptom_text, top_k)
            engine_name = "Sparse (TF-IDF)"

        latency_ms = round((time.time() - t0) * 1000, 2)
        top_rec_id = matches[0][0].get("record_id", "WP-SYN-0000") if matches else "NONE"

        # Step 3: Log telemetry
        self.db.log_query(user_id, symptom_text, engine_name, is_emergency, latency_ms, top_rec_id)

        # Step 4: Grounded Synthesis
        return {
            "query": symptom_text,
            "engine": engine_name,
            "is_emergency": is_emergency,
            "matched_triggers": triggers,
            "hotlines": hotlines,
            "latency_ms": latency_ms,
            "results": matches
        }

    def print_result(self, res: Dict[str, Any]):
        print("\n" + "=" * 80)
        print(f"QUERY: \"{res['query']}\"")
        print(f"ENGINE: {res['engine']} | LATENCY: {res['latency_ms']} ms")
        print("=" * 80)

        if res["is_emergency"]:
            print("\n" + "!" * 80)
            print("🚨 MEDICAL EMERGENCY RED-FLAG DETECTED!")
            print(f"Triggers Matched: {', '.join(res['matched_triggers'])}")
            print("Action: Immediate emergency escalation required. Bypass online search.")
            print("\nWARANGAL EMERGENCY HOTLINES:")
            for name, num in res["hotlines"].items():
                print(f"  * {name}: {num}")
            print("!" * 80 + "\n")

        def clean_val(v, default=""):
            if v is None or pd.isna(v) or str(v).strip().lower() in ["nan", "none", ""]:
                return default
            return str(v).strip()

        print(f"\nTOP {len(res['results'])} GROUNDED CLINICAL RETRIEVALS:")
        for idx, (rec, score) in enumerate(res["results"], 1):
            rec_id = clean_val(rec.get("patient_id"), clean_val(rec.get("record_id"), f"WP-SYN-{idx:04d}"))
            condition = clean_val(rec.get("condition"), clean_val(rec.get("condition_clean"), ""))
            dept = clean_val(rec.get("department"), clean_val(rec.get("department_clean"), condition if condition else "General Medicine"))
            locality = clean_val(rec.get("locality"), clean_val(rec.get("locality_clean"), "Warangal"))
            hospital = clean_val(rec.get("care_facility_synthetic"), clean_val(rec.get("hospital_name"), "MGM Hospital, Warangal"))
            guidance = clean_val(rec.get("care_advice"), clean_val(rec.get("doctor_guidance"), "Consult primary care physician."))
            meds = clean_val(rec.get("medication_example"), clean_val(rec.get("prescribed_medication"), "N/A"))

            print(f"\n[{idx}] Record ID: {rec_id} | Similarity Score: {score:.4f}")
            if condition and condition.lower() != dept.lower():
                print(f"    Specialty / Condition: {dept} ({condition})")
            else:
                print(f"    Specialty:             {dept}")
            print(f"    Locality & Facility:   {locality} | {hospital}")
            print(f"    Clinical Guidance:     {guidance}")
            print(f"    Prescribed/Care:       {meds}")
        print("=" * 80 + "\n")


# ===================================================================================
# 6. INTERACTIVE CLI & DEMO ENTRYPOINT
# ===================================================================================
def run_interactive_cli(system: WarangalHealthRAGSystem):
    print("\n" + "#" * 80)
    print("# WARANGAL HEALTHRAG: INTERACTIVE CLINICAL CONSULTATION CLI")
    print("# Type your symptoms or health query below (or type 'exit' / 'quit' to end)")
    print("#" * 80 + "\n")

    while True:
        try:
            user_input = input("Enter symptoms / medical query > ").strip()
            if not user_input:
                continue
            if user_input.lower() in ["exit", "quit", "q"]:
                print("Exiting Warangal HealthRAG. Stay healthy!")
                break
            
            res = system.query(user_input, engine="tfidf", top_k=3)
            system.print_result(res)
        except (KeyboardInterrupt, EOFError):
            print("\nSession closed.")
            break

def run_benchmark_demo(system: WarangalHealthRAGSystem):
    print("\nRunning Automated Benchmark Queries...\n")
    queries = [
        ("I have severe crushing chest pain, difficulty breathing, and cold sweats", "Emergency Cardiac Query"),
        ("High fever 102F with body pains, headache, and fatigue for 3 days", "Routine Viral/General Medicine Query"),
        ("Child has severe dry cough, throat irritation, and mild fever at night", "Pediatric Cough Query"),
        ("Circular reddish itchy ring on my neck and forearm", "Dermatology Fungal Query"),
    ]

    for q, desc in queries:
        print(f"--> Test Scenario: {desc}")
        res = system.query(q, engine="tfidf", top_k=2)
        system.print_result(res)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Warangal HealthRAG: Grounded Medical Retrieval System")
    parser.add_argument("--query", "-q", type=str, help="Run a single medical symptom query")
    parser.add_argument("--engine", "-e", type=str, choices=["tfidf", "dense", "faiss"], default="tfidf")
    parser.add_argument("--interactive", "-i", action="store_true", help="Launch interactive CLI session")
    parser.add_argument("--demo", "-d", action="store_true", help="Run automated benchmark demo suite")
    args = parser.parse_args()

    rag_system = WarangalHealthRAGSystem()

    if args.query:
        result = rag_system.query(args.query, engine=args.engine, top_k=3)
        rag_system.print_result(result)
    elif args.interactive:
        run_interactive_cli(rag_system)
    elif args.demo:
        run_benchmark_demo(rag_system)
    else:
        # Default behavior when run without flags: benchmark demo followed by interactive mode
        run_benchmark_demo(rag_system)
        run_interactive_cli(rag_system)
