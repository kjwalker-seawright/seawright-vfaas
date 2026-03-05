import io
import json
import requests
import streamlit as st

# VFaaS backend
API = st.secrets.get("API_URL", "http://127.0.0.1:8000")
# LibertyOS backend
LIBERTY_API = st.secrets.get("LIBERTY_API_URL", "http://127.0.0.1:8001")

st.set_page_config(page_title="Liberty OS VFaaS", layout="wide")
st.title("Liberty OS — Virtual Foundry-as-a-Service")

# Session state to persist current job across reruns
if "current_job" not in st.session_state:
    st.session_state.current_job = None

with st.sidebar:
    st.subheader("Upload a Part")
    customer_id = st.text_input("Customer ID", value="demo")
    material = st.selectbox("Material", [
        "Al6061", "Al7075", "SS304", "SS316", "Ti6Al4V", "Brass",
        "303SS", "DuctileIron_65-45-12",
        "SyntacticFoam_LD", "SyntacticFoam_MD", "SyntacticFoam_HD",
    ])
    cat_options = ["general_cnc", "hydraulic_manifold", "foam_structure"]
    cat_default = 2 if material.startswith("SyntacticFoam") else 0
    part_category = st.selectbox("Part Category", cat_options, index=cat_default)
    density_override = None
    if material.startswith("SyntacticFoam"):
        density_override = st.number_input(
            "Density override (g/cm3) — leave 0 to use default for grade",
            min_value=0.0, max_value=2.0, value=0.0, step=0.01,
        )
        if density_override == 0.0:
            density_override = None
    file = st.file_uploader("CAD File (.step/.stp/.stl/.obj)", type=["step", "stp", "stl", "obj"])
    go = st.button("Analyze & Quote")

col1, col2 = st.columns([1, 1])


def post_job(customer_id: str, material: str, file, density_override=None, part_category=None):
    files = {"file": (file.name, io.BytesIO(file.read()), "application/octet-stream")}
    data = {"customer_id": customer_id, "material": material}
    if density_override is not None:
        data["density_override"] = str(density_override)
    if part_category:
        data["part_category"] = part_category
    r = requests.post(f"{API}/v1/vfaas/jobs", data=data, files=files, timeout=60)
    r.raise_for_status()
    return r.json()


def get_pdf(job_id: str) -> bytes:
    r = requests.get(f"{API}/v1/vfaas/jobs/{job_id}/quote.pdf", timeout=60)
    r.raise_for_status()
    return r.content


def pretty(obj):
    st.code(json.dumps(obj, indent=2), language="json")


def send_to_liberty(job: dict, customer_id: str):
    """
    Push a VFaaS job into LibertyOS via /jobs/from_vfaas.
    Includes VFaaS sim.op_times_hr for Time Alignment.
    """

    # DFM flags → list of codes/messages
    dfm = (job.get("dfm", {}) or {})
    issues = dfm.get("issues", []) or []
    dfm_flags = []
    for i in issues:
        code = i.get("code") or i.get("message")
        if code:
            dfm_flags.append(code)

    quote = job["quote"]

    # Choose part_id:
    part_manifest = job.get("part") or {}
    part_id = part_manifest.get("part_id") or job.get("job_id")

    # Estimated machining time (minutes) - still used as a job-level aggregate
    # For now, use machining op time if present, else total cycle time.
    sim = job.get("sim", {}) or {}
    op_times = sim.get("op_times_hr", {}) or {}
    machining_keys = [k for k in op_times.keys() if "machining@" in k.lower()]
    if machining_keys:
        mach_hr = float(op_times.get(machining_keys[0], 0.0))
    else:
        mach_hr = float(sim.get("total_cycle_time_hr", 0.0))
    est_mach_min = int(mach_hr * 60)

    # NEW: send op_times_hr verbatim for LibertyOS storage
    vfaas_op_times_hr = sim.get("op_times_hr") or None

    payload = {
        "customer_name": customer_id,
        "part_id": part_id,
        "quantity": 1,
        "vfaas_job_id": job.get("job_id"),
        "quoted_price": float(quote["price_usd"]),
        "quoted_lead_time_days": int(quote["p50_days"]),
        "estimated_machining_time_min": est_mach_min,
        "dfm_flags": dfm_flags,
        "vfaas_op_times_hr": vfaas_op_times_hr,  # <-- Time Alignment Step 1
        # "due_date": ...  # optional; LibertyOS derives if missing
    }

    r = requests.post(f"{LIBERTY_API}/jobs/from_vfaas", json=payload, timeout=10)

    if r.status_code != 200:
        st.error(f"LibertyOS returned {r.status_code}: {r.text}")
        return None

    return r.json()


# Restore job from session if we already have one
job = st.session_state.current_job

# If user clicked Analyze & Quote with a file, create a new job
if go and file:
    with st.spinner("Analyzing geometry, running DFM, simulating, and quoting…"):
        job = post_job(customer_id, material, file, density_override=density_override, part_category=part_category)
        st.session_state.current_job = job  # persist for future reruns

# If we have a job (from this run or a previous one), show summary + DFM + buttons
if job:
    with col1:
        st.subheader("Summary")
        part = job.get("part", {})
        bbox = part.get("bbox_mm", [0, 0, 0])
        st.metric("Quoted Price (USD)", f"${job['quote']['price_usd']:,.2f}")
        st.metric("Lead Time", f"P50 {job['quote']['p50_days']} d | P90 {job['quote']['p90_days']} d")
        st.write(f"**Material:** {part.get('material')}")
        st.write(f"**BBox (mm):** {bbox[0]:.1f} × {bbox[1]:.1f} × {bbox[2]:.1f}")
        st.write(f"**Stock (mm):** { ' × '.join(str(int(x)) for x in part.get('block_dims_mm', [])) }")
        if part.get("block_volume_mm3", 0):
            fill = part["part_volume_mm3"] / part["block_volume_mm3"]
            st.write(f"**Fill Ratio:** {fill:.3f}")
        st.write(f"**Mass (est):** {part.get('mass_est_kg',0):.3f} kg")
        st.write(f"**Route:** {' → '.join(job['route']['process_sequence']).title()}")

        pdf = get_pdf(job["job_id"])
        st.download_button("⬇️ Download Quote PDF", data=pdf, file_name=f"quote_{job['job_id']}.pdf", mime="application/pdf")

        if st.button("📤 Send to LibertyOS", key="send_to_liberty"):
            liberty_job = send_to_liberty(job, customer_id)
            if liberty_job:
                st.success(
                    f"Sent to LibertyOS as Job #{liberty_job['id']} "
                    f"(source={liberty_job.get('source', 'unknown')}, "
                    f"status={liberty_job.get('status', 'unknown')})"
                )

    with col2:
        st.subheader("DFM Findings")
        issues = (job.get("dfm", {}) or {}).get("issues", [])
        if not issues:
            st.success("No DFM issues flagged.")
        else:
            sev_colors = {"low": "#4caf50", "medium": "#ff9800", "high": "#f44336"}
            for i in issues:
                sev_raw = (i.get("severity") or "").lower()
                msg = i.get("message") or i.get("code") or ""
                color = sev_colors.get(sev_raw, "#757575")
                sev_label = sev_raw.capitalize() if sev_raw else "Info"
                badge = (
                    f"<span style='background-color:{color};"
                    f" color:white; padding:2px 6px; border-radius:4px;"
                    f" font-size:0.8em; font-weight:600;'>{sev_label}</span>"
                )
                st.markdown(f"{badge} &nbsp; {msg}", unsafe_allow_html=True)

        # Inspection Plan (if present)
        inspection = job.get("inspection")
        if inspection and inspection.get("tests"):
            st.subheader("Inspection Plan")
            for t in inspection["tests"]:
                desc = t.get("description") or t["test_type"].replace("_", " ").title()
                criteria = t.get("acceptance_criteria", {})
                criteria_str = ", ".join(f"{k}: {v}" for k, v in criteria.items()) if criteria else "Per drawing"
                st.write(f"**{desc}** — {criteria_str} ({t['est_time_hr']:.2f} hr)")

    # CAD download for current job
    cad_bytes = None
    try:
        cad_bytes = requests.get(f"{API}/v1/vfaas/jobs/{job['job_id']}/cad", timeout=30).content
    except Exception:
        cad_bytes = None

    if cad_bytes:
        st.download_button(
            "📦 Download Original CAD",
            data=cad_bytes,
            file_name=f"{job['job_id']}_source.step",
            mime="application/octet-stream",
        )

st.divider()
st.subheader("Recent Jobs")
try:
    jobs = requests.get(f"{API}/v1/vfaas/jobs?limit=10", timeout=10).json()
    if not jobs:
        st.info("No jobs yet.")
    else:
        for j in jobs:
            jid = j["job_id"]
            price = j["quote"]["price_usd"]
            colA, colB, colC = st.columns([4, 1, 1])
            with colA:
                st.write(f"• {jid} — ${price:,.2f} — P50 {j['quote']['p50_days']}d")
            with colB:
                try:
                    pdf = requests.get(f"{API}/v1/vfaas/jobs/{jid}/quote.pdf", timeout=15).content
                    st.download_button("PDF", data=pdf, file_name=f"quote_{jid}.pdf", mime="application/pdf", key=f"pdf_{jid}")
                except Exception:
                    st.button("PDF", disabled=True, key=f"pdf_{jid}")
            with colC:
                try:
                    cad = requests.get(f"{API}/v1/vfaas/jobs/{jid}/cad", timeout=15).content
                    st.download_button("CAD", data=cad, file_name=f"{jid}_source.step", mime="application/octet-stream", key=f"cad_{jid}")
                except Exception:
                    st.button("CAD", disabled=True, key=f"cad_{jid}")
except Exception:
    st.info("Start the API to list recent jobs.")




