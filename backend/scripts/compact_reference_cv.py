"""Compact the supplied three-page CV. This script requires PyMuPDF."""

from pathlib import Path

import pymupdf as pdf


def bands(page):
    regions = [
        (line["bbox"][1], line["bbox"][3])
        for block in page.get_text("dict")["blocks"]
        for line in block.get("lines", [])
        if any(span["text"].strip() for span in line["spans"])
    ]
    regions.extend((image["bbox"][1], image["bbox"][3]) for image in page.get_image_info())
    for drawing in page.get_drawings():
        rect = drawing["rect"]
        if rect.width > 100 and rect.height < 2:
            regions.append((rect.y0 - 0.4, rect.y1 + 0.4))
    merged = []
    for top, bottom in sorted(regions):
        if merged and top - merged[-1][1] < 2.4:
            merged[-1][1] = max(bottom, merged[-1][1])
        else:
            merged.append([top, bottom])
    return merged


def compact(source, output):
    with pdf.open(source) as original, pdf.open() as result:
        if len(original) != 3:
            raise ValueError("Expected the supplied three-page CV")
        width, height = original[0].rect.width, original[0].rect.height
        groups = [[], []]
        for i, page in enumerate(original):
            for top, bottom in bands(page):
                # Keep the remaining Jazi experience and technology lines together.
                group = 0 if i == 0 or (i == 1 and top < 210) else 1
                groups[group].append((i, max(0, top - 0.3), min(height, bottom + 0.3)))
        for group in groups:
            page = result.new_page(width=width, height=height)
            slices_height = sum(bottom - top for _, top, bottom in group)
            natural_gaps = [
                max(1.1, top - previous_bottom) if source_index == previous_index else 5
                for (previous_index, _, previous_bottom), (source_index, top, _) in zip(group, group[1:])
            ]
            max_gap = next(
                (n / 10 for n in range(50, 9, -1)
                 if slices_height + sum(min(n / 10, gap) for gap in natural_gaps) <= height - 68),
                None,
            )
            if max_gap is None:
                raise ValueError("Reference content does not fit in the two-page print margins")
            y = 34
            for j, (source_index, top, bottom) in enumerate(group):
                if j:
                    y += min(max_gap, natural_gaps[j - 1])
                clip = pdf.Rect(0, top, width, bottom)
                with pdf.open() as trimmed:
                    trimmed.insert_pdf(original, from_page=source_index, to_page=source_index, links=False)
                    source_page = trimmed[0]
                    # Physically remove out-of-band text before adding the clipped
                    # vector content, so text extractors do not see duplicate text.
                    for a, b in ((0, top), (bottom, height)):
                        if b > a:
                            source_page.add_redact_annot(pdf.Rect(0, a, width, b), fill=False, cross_out=False)
                    source_page.apply_redactions(images=0, graphics=0, text=0)
                    page.show_pdf_page(pdf.Rect(0, y, width, y + clip.height), trimmed, 0, clip=clip)
                for link in original[source_index].get_links():
                    visible = link["from"] & clip
                    if link["kind"] == pdf.LINK_URI and not visible.is_empty:
                        page.insert_link({"kind": pdf.LINK_URI, "from": visible + (0, y - top, 0, y - top), "uri": link["uri"]})
                y += clip.height
        result.set_metadata({"title": "Muhammad Sarim - Full Stack Developer CV"})
        result.save(output, garbage=4, deflate=True)


if __name__ == "__main__":
    folder = Path(__file__).resolve().parents[2] / "data" / "cvs"
    compact(folder / "Muhammad_Sarim_FullStack_Developer.pdf",
            folder / "Muhammad_Sarim_FullStack_Developer_2pages.pdf")
