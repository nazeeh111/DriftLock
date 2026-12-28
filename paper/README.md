# Manuscript

[Read the PDF](manuscript.pdf) or [download the unbranded submission source](source.zip). The archive contains the complete LaTeX article and two figures at its root. References are embedded. The source is also editable in [source/main.tex](source/main.tex).

To compile the archived copy from a checkout with TeX installed, use a new directory.

```sh
mkdir -p work/article
unzip -o paper/source.zip -d work/article
cd work/article
tectonic main.tex
```

The recorded PDF was compiled from the extracted ZIP with Tectonic 0.17.0 and a local TeX bundle. All 13 pages were visually inspected. The article deliberately omits author names, affiliations and a submission date. Add the authors' metadata and disclosures before submission. No arXiv submission or endorsement is implied.

The [reproduction guide](../docs/reproduction.md) explains how to regenerate the results, figures and archive. The [experimental note](../docs/evidence.md) distinguishes the published estimates used for calibration checks from the unavailable raw archive.
