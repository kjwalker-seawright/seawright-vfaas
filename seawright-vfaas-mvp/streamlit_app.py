import io
import json
import requests
import streamlit as st

API = st.secrets.get("API_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="Liberty OS VFaaS", layout="wide")
st.title("Liberty OS — Virtual Foundry-as-a-Service")

with st.sidebar:
    st.subheader("Upload a Part")
    customer_id = st.text_input("Customer ID", value="demo")
    material = st.selectbox("Material", ["Al6061", "Al7075", "SS304", "SS316", "Ti6Al4V", "Brass"])
    file = st.file_uploader("CAD File (.step/.stp/.stl/.obj)", type=["step","stp","stl","obj"])
    go = st.button("Analyze & Quote")

col1, col2 = st.columns([1,1])

def post_job(customer_id: str, material: str, file):
    files = {"file": (file.name, io.BytesIO(file.read()), "application/octet-stream")}
    data = {"customer_id": customer_id, "material": material}
    r = requests.post(f"{API}/v1/vfaas/jobs", data=data, files=files, timeout=60)
    r.raise_for_status()
    return r.json()

def get_pdf(job_id: str) -> bytes:
    r = requests.get(f"{API}/v1/vfaas/jobs/{job_id}/quote.pdf", timeout=60)
    r.raise_for_status()
    return r.content

def pretty(obj):
    st.code(json.dumps(obj, indent=2), language="json")

if go and file:
    with st.spinner("Analyzing geometry, running DFM, simulating, and quoting…"):
        job = post_job(customer_id, material, file)

    with col1:
        st.subheader("Summary")
        part = job.get("part", {})
        bbox = part.get("bbox_mm", [0,0,0])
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

    with col2:
        st.subheader("DFM Findings")
        issues = (job.get("dfm", {}) or {}).get("issues", [])
        if not issues:
            st.success("No DFM issues flagged.")
        else:
            for i in issues:
                st.write(f"- **{i['severity'].title()}** — {i.get('message') or i['code']}")

        st.subheader("Details (raw JSON)")
        pretty(job)

cad_bytes = None
try:
    cad_bytes = requests.get(f"{API}/v1/vfaas/jobs/{job['job_id']}/cad", timeout=30).content
except Exception:
    cad_bytes = None

if cad_bytes:
    st.download_button("📦 Download Original CAD", data=cad_bytes,
                       file_name=f"{job['job_id']}_source.step", mime="application/octet-stream")

st.divider()
st.subheader("Recent Jobs")
try:
    jobs = requests.get(f"{API}/v1/vfaas/jobs?limit=10", timeout=10).json()
    if not jobs:
        st.info("No jobs yet.")
    else:
        for j in jobs:
            jid = j["job_id"]; price = j["quote"]["price_usd"]
            colA, colB, colC = st.columns([4,1,1])
            with colA:
                st.write(f"• {jid} — ${price:,.2f} — P50 {j['quote']['p50_days']}d")
            with colB:
                try:
                    pdf = requests.get(f"{API}/v1/vfaas/jobs/{jid}/quote.pdf", timeout=15).content
                    st.download_button("PDF", data=pdf, file_name=f"quote_{jid}.pdf",
                                       mime="application/pdf", key=f"pdf_{jid}")
                except Exception:
                    st.button("PDF", disabled=True, key=f"pdf_{jid}")
            with colC:
                try:
                    cad = requests.get(f"{API}/v1/vfaas/jobs/{jid}/cad", timeout=15).content
                    st.download_button("CAD", data=cad, file_name=f"{jid}_source.step",
                                       mime="application/octet-stream", key=f"cad_{jid}")
                except Exception:
                    st.button("CAD", disabled=True, key=f"cad_{jid}")
except Exception:
    st.info("Start the API to list recent jobs.")


