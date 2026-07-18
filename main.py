import json

from search_agent import SearchAgent
from scraping_agent import ScrapingAgent
from analysis_agent import AnalysisAgent
from report_generator import ReportGenerator


def main():
    print("=" * 60)
    print("AI Interview Preparation Agent")
    print("=" * 60)

    company_name = input("Enter company name: ").strip()
    role = input("Enter role (optional): ").strip()

    if not role:
        role = None

    print("\n[1/5] Discovering sources")

    search_agent = SearchAgent()

    urls = []

    company_domain = search_agent.guess_company_domain(company_name)
    if company_domain:
        urls.append(company_domain)
        urls.extend(search_agent.build_subpage_urls(company_domain))

    wiki_url = search_agent.find_wikipedia_url(company_name)
    if wiki_url:
        urls.append(wiki_url)

    linkedin_url = search_agent.find_linkedin_url(company_name)
    if linkedin_url:
        urls.append(linkedin_url)

    news_urls = search_agent.find_news_urls(company_name)
    urls.extend(news_urls)

    reddit_threads = search_agent.search_reddit_discussions(
        company_name,
        role=role
    )

    urls = list(dict.fromkeys(urls))

    print(f"Found {len(urls)} URLs")

    print("\n[2/5] Scraping content...")

    raw_pages = []

    with ScrapingAgent() as scraper:
        for url in urls:
            try:
                page = scraper.fetch_page(url)
                if page:
                    raw_pages.append(page)
            except Exception as e:
                print(f"Failed: {url}")
                print(e)

    print(f"Collected {len(raw_pages)} pages")

    print("\n[3/5] Running analysis...")

    analysis_agent = AnalysisAgent()

    company_data = analysis_agent.synthesize(
        company_name=company_name,
        raw_pages=raw_pages,
        role=role,
        reddit_threads=reddit_threads,
    )

    role_data = None

    if role:
        print("\n[4/5] Generating role preparation...")
        role_data = analysis_agent.synthesize_role_prep(
            company_name=company_name,
            role=role,
            reddit_threads=reddit_threads,
            company_summary=company_data,
        )

    print("\n[5/5] Building report...")

    report_generator = ReportGenerator()

    extras = report_generator.generate_extras(
        company_name=company_name,
        company_data=company_data,
        role=role,
        role_data=role_data,
    )

    final_report_pdf = report_generator.build_pdf_report(
        company_name=company_name,
        company_data=company_data,
        extras=extras,
        role=role,
        role_data=role_data,
    )

    cheat_sheet_pdf = report_generator.build_pdf_cheat_sheet(
        company_name=company_name,
        company_data=company_data,
        extras=extras,
    )

    paths = report_generator.save_outputs(
        company_name=company_name,
        raw_data={
            "pages": raw_pages,
            "reddit_threads": reddit_threads,
        },
        cleaned_data=company_data,
        final_report_pdf=final_report_pdf,
        cheat_sheet_pdf=cheat_sheet_pdf,
    )

    print("\nDone!")
    print("\nGenerated files:")

    for name, path in paths.items():
        print(f"{name}: {path}")


if __name__ == "__main__":
    main()
