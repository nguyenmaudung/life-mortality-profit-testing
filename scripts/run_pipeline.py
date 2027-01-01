"""Rebuild every published number, figure, workbook and document.

Usage: python -m scripts.download_data && python -m scripts.run_pipeline
"""

from lifecont import data, excel, pipeline, plots, report

ROOT = pipeline.ROOT


def main() -> None:
    md = data.load()
    study = pipeline._rounded(pipeline.study(md))
    pipeline.write_json(ROOT / "reports" / "study.json", study)
    pipeline.write_json(ROOT / "reports" / "data_audit.json", md.audit)
    excel.write_workbook(ROOT / "reports" / "profit_test.xlsx", study["profit_test"])
    plots.write_all(study, ROOT / "reports" / "figures")
    values = report.context(study)
    values["TABLES_CHECKED"] = str(md.audit["tables_checked"])
    templates = ROOT / "docs" / "templates"
    report.render(templates / "README.md.tmpl", ROOT / "README.md", values)
    report.render(
        templates / "INTERVIEW_DEFENSE.md.tmpl", ROOT / "docs" / "INTERVIEW_DEFENSE.md", values
    )
    print("reports, figures, workbook and documents rebuilt")


if __name__ == "__main__":
    main()
