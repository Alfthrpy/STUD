from stud_flow.tools.toc_tool import write_reference_toc

reference = write_reference_toc(output_path="test_toc.md", max_depth=2, max_entries_per_pdf=150)
print(reference)