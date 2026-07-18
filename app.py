"""
app.py
------
Streamlit front-end for the AI Interview / Meeting Preparation Agent.

Run with:
    streamlit run app.py

This replaces the old terminal-based main.py workflow: enter a company
(and optional role) in the browser, watch the 5 pipeline stages run,
then read the briefing on screen and download it as a PDF.
"""

import os

import streamlit as st

# If the Gemini key is provided via Streamlit secrets (st.secrets) rather
# than a .env file, pull it into the environment before config.py loads.
try:
    if "GEMINI_API_KEY" in st.secrets and not os.getenv("GEMINI_API_KEY"):
        os.environ["GEMINI_API_KEY"] = st.secrets["GEMINI_API_KEY"]
except Exception:
    pass  # no secrets.toml present -- fine, config.py will fall back to .env

import config
import cache
from search_agent import SearchAgent
from scraping_agent import ScrapingAgent
from analysis_agent import AnalysisAgent
from report_generator import ReportGenerator

st.set_page_config(
    page_title="AI Meeting Prep Agent",
    page_icon="📋",
    layout="centered",
)

st.title("📋 AI Meeting Preparation Agent")
st.caption(
    "Researches a company (official site, Wikipedia, LinkedIn, news, "
    "Reddit) and builds a downloadable PDF briefing -- optionally "
    "tailored to a specific role."
)

if not config.GEMINI_API_KEY:
    st.error(
        "GEMINI_API_KEY is not set. Add it to a `.env` file next to "
        "app.py (GEMINI_API_KEY=your_key) or, if deploying on Streamlit "
        "Community Cloud, add it under **Settings → Secrets**."
    )
    st.stop()

with st.form("prep_form"):
    company_name = st.text_input("Company name", placeholder="e.g. Microsoft")
    role = st.text_input("Target role (optional)", placeholder="e.g. Product Manager")
    force_refresh = st.checkbox(
        "Force a fresh run (ignore cached result from the last 6 hours)",
        value=False,
        help="Re-running the same company normally reuses the previous "
             "result so repeat demos stay consistent. Check this to "
             "re-search and re-scrape from scratch.",
    )
    submitted = st.form_submit_button("Generate briefing", type="primary")

if submitted:
    if not company_name.strip():
        st.warning("Please enter a company name.")
        st.stop()

    role = role.strip() or None
    company_name = company_name.strip()

    # Cache the whole pipeline result (not just individual page fetches) so
    # that re-running the same company shortly after gives back the SAME
    # report instead of a possibly-worse one. The search/discovery step
    # (finding the official site, Wikipedia, LinkedIn, news URLs) hits
    # DuckDuckGo live on every run and isn't itself cached -- a second run
    # minutes later can turn up a different (or soft-rate-limited, thinner)
    # set of source URLs, which shows up downstream as the LLM honestly
    # reporting "not enough information" for fields it found the first
    # time. Caching the full synthesized result avoids that inconsistency
    # for repeat demos, while "Force a fresh run" lets you bypass it.
    pipeline_cache_key = f"pipeline::{company_name.lower()}::{(role or '').lower()}"
    cached_result = None if force_refresh else cache.get_cached(pipeline_cache_key)

    if cached_result:
        with st.status("Loading cached result...", expanded=False) as status:
            status.write(
                f"Found a result for '{company_name}' from the last 6 hours -- "
                f"reusing it for consistency. Check 'Force a fresh run' above "
                f"to re-research instead."
            )
            company_data = cached_result["company_data"]
            extras = cached_result["extras"]
            role_data = cached_result.get("role_data") if role else None
            raw_pages = cached_result.get("raw_pages", [])
            reddit_threads = cached_result.get("reddit_threads", [])
            status.update(label="Loaded from cache", state="complete", expanded=False)

    else:
        with st.status("Running research pipeline...", expanded=True) as status:
            # 1. Discover sources ---------------------------------------------
            status.write("**[1/5] Discovering sources** (official site, Wikipedia, LinkedIn, news, Reddit)")
            search_agent = SearchAgent()

            urls = []
            company_domain = search_agent.guess_company_domain(company_name)
            if company_domain:
                urls.append(company_domain)
                urls.extend(search_agent.build_subpage_urls(company_domain))

            wiki_url = search_agent.find_wikipedia_url(company_name)
            if wiki_url:
                urls.append(wiki_url)
                status.write(f"- Wikipedia: {wiki_url}")

            linkedin_url = search_agent.find_linkedin_url(company_name)
            if linkedin_url:
                urls.append(linkedin_url)
                status.write(f"- LinkedIn: {linkedin_url}")
            else:
                status.write("- LinkedIn: no company page found")

            news_urls = search_agent.find_news_urls(company_name)
            urls.extend(news_urls)

            reddit_threads = search_agent.search_reddit_discussions(company_name, role=role)

            urls = list(dict.fromkeys(urls))
            status.write(f"Found {len(urls)} URLs and {len(reddit_threads)} Reddit threads.")

            # 2. Scrape ---------------------------------------------------------
            status.write("**[2/5] Scraping content...** (LinkedIn often blocks headless browsers, so that page may come back thin)")
            raw_pages = []
            with ScrapingAgent() as scraper:
                for url in urls:
                    try:
                        page = scraper.fetch_page(url)
                        if page:
                            raw_pages.append(page)
                    except Exception as e:
                        status.write(f"- Failed: {url} ({e})")
            status.write(f"Collected {len(raw_pages)} pages.")

            # 3. Analyze ----------------------------------------------------
            status.write("**[3/5] Running analysis...**")
            analysis_agent = AnalysisAgent()
            company_data = analysis_agent.synthesize(
                company_name=company_name,
                raw_pages=raw_pages,
                role=role,
                reddit_threads=reddit_threads,
            )

            # 4. Role prep ----------------------------------------------------
            role_data = None
            if role:
                status.write(f"**[4/5] Generating role preparation for '{role}'...**")
                role_data = analysis_agent.synthesize_role_prep(
                    company_name=company_name,
                    role=role,
                    reddit_threads=reddit_threads,
                    company_summary=company_data,
                )

            # 5. Build report ----------------------------------------------
            status.write("**[5/5] Building PDF report...**")
            report_generator = ReportGenerator()
            extras = report_generator.generate_extras(
                company_name=company_name,
                company_data=company_data,
                role=role,
                role_data=role_data,
            )

            status.update(label="Done!", state="complete", expanded=False)

        # Cache the full synthesized result (not the PDF bytes -- those are
        # cheap to rebuild deterministically from this same data) so a
        # repeat run on this company+role within 6 hours is reproducible.
        cache.set_cached(pipeline_cache_key, {
            "company_data": company_data,
            "extras": extras,
            "role_data": role_data,
            "raw_pages": raw_pages,
            "reddit_threads": reddit_threads,
        })

    # PDFs are always (re)built fresh from company_data/extras/role_data,
    # whether that data just came from a live run or from cache.
    report_generator = ReportGenerator()
    report_pdf_bytes = report_generator.build_pdf_report(
        company_name=company_name,
        company_data=company_data,
        extras=extras,
        role=role,
        role_data=role_data,
    )
    cheat_sheet_pdf_bytes = report_generator.build_pdf_cheat_sheet(
        company_name=company_name,
        company_data=company_data,
        extras=extras,
    )
    report_generator.save_outputs(
        company_name=company_name,
        raw_data={"pages": raw_pages, "reddit_threads": reddit_threads},
        cleaned_data=company_data,
        final_report_pdf=report_pdf_bytes,
        cheat_sheet_pdf=cheat_sheet_pdf_bytes,
    )

    # Persist across reruns triggered by the download buttons below
    st.session_state["report_pdf"] = report_pdf_bytes
    st.session_state["cheat_sheet_pdf"] = cheat_sheet_pdf_bytes
    st.session_state["company_data"] = company_data
    st.session_state["extras"] = extras
    st.session_state["company_name"] = company_name

# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------
if "report_pdf" in st.session_state:
    company_data = st.session_state["company_data"]
    extras = st.session_state["extras"]
    safe_name = st.session_state["company_name"].replace(" ", "_")

    st.subheader("Briefing ready")

    col1, col2 = st.columns(2)
    with col1:
        st.download_button(
            "⬇️ Download full briefing (PDF)",
            data=st.session_state["report_pdf"],
            file_name=f"{safe_name}_briefing.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
    with col2:
        st.download_button(
            "⬇️ Download cheat sheet (PDF)",
            data=st.session_state["cheat_sheet_pdf"],
            file_name=f"{safe_name}_cheat_sheet.pdf",
            mime="application/pdf",
            use_container_width=True,
        )

    st.markdown("### Executive Summary")
    st.write(company_data.get("overview") or "Not available.")

    snap = {
        "Industry": company_data.get("industry"),
        "Headquarters": company_data.get("headquarters"),
        "Founded": company_data.get("founded"),
        "CEO": company_data.get("ceo"),
        "Employees": company_data.get("employee_count"),
    }
    st.table({k: (v or "Unknown") for k, v in snap.items()})

    score = extras.get("confidence_score", "N/A")
    st.metric("Confidence score", f"{score}/10")

    with st.expander("View extracted research data"):
        st.json(company_data)
