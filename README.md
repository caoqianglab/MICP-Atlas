# MICP Atlas

**Which studies determine the reported performance of a biocemented material?**

[**Download for Windows x64**](https://github.com/caoqianglab/MICP-Atlas/releases/download/v2.1.1/MICP-Atlas-2.1.1-Windows-x64.zip)　·　[Illustrated guide (PDF)](https://github.com/caoqianglab/MICP-Atlas/releases/download/v2.1.1/MICP-Atlas-2.1.1-Guide.pdf)　·　[Read online](docs/guide.md)　·　[Source code](https://github.com/caoqianglab/MICP-Atlas/releases/download/v2.1.1/MICP-Atlas-2.1.1-Source.zip)

A single hydraulic conductivity measurement can appear in a results table, recur beside its uncertainty and feature in the abstract. For researchers comparing materials produced by microbially induced carbonate precipitation (MICP), each appearance raises two distinct questions. **Which entries represent distinct observations? How much does each study influence the estimate?**

A bibliography establishes where the evidence comes from. A pooled table gives a numerical summary. The missing link is the connection between a decision about one reported value and its consequence for the summary across studies.

MICP Atlas makes that connection explicit. It preserves the published location of each measurement, separates the review of individual values from the selection of studies and recalculates the estimate under alternative source selections. In a comparison of treated sands, **either of two additional studies lowered the median by 10.20% when admitted separately. Together, they lowered it by 49.18%.** The same measurement decisions underlie all four estimates.

## One observation, two decisions

The distinction matters most when papers report several groups, repeat observations across tables or highlight a particular result in an abstract. A reviewer can keep a study, count a repeated measurement once and retain both locations for inspection. The same reviewer can then set the entire study aside and measure its influence without repeating the extraction.

![Literature and local measurements enter a common record. Review of the measurement and selection of its source determine eligibility for analysis and export.](docs/figures/workflow.png)

*Figure 1. From reported measurement to study-level estimate. The original value, unit and location accompany the record through review. A value contributes when the measurement and its source are both eligible.* [Vector figure](docs/figures/workflow.svg)

MICP Atlas groups measurements by outcome, standard unit, material, scale and reporting basis. Within each group, it takes the median of the accepted measurements from each study and then the median across studies. A paper that reports seven groups therefore carries the same weight as a paper that reports one.

## Why two studies together changed the estimate

**How sensitive is the reported hydraulic conductivity of MICP-treated sand to the choice of studies?** A search yielded 31 candidate values from five publications. Review identified 19 eligible measurements. Holding those decisions fixed isolates the contribution of source selection.

![The study medians for four source selections were 24.50, 22.00, 22.00 and 12.45 in units of ten to the minus six metres per second.](docs/figures/sensitivity.png)

*Figure 2. Hydraulic conductivity of treated sand. The open circle marks the estimate with all flagged sources excluded. Each filled circle shows a different selection of the same reviewed evidence. The percentage change is relative to the open circle.* [Vector figure](docs/figures/sensitivity.svg)

Two study medians, 22.00 and 27.00, set the reference at **24.50** in units of 10⁻⁶ m/s. Adding either 2.90 or 1.20 leaves 22.00 in the middle. Adding both changes the central pair to 2.90 and 22.00, giving **12.45**. The four selections reveal precisely how the composition of the literature moves the estimate.

The two additions also illustrate distinct evidence decisions. In [S6](https://doi.org/10.1371/journal.pone.0329673), Tables 6 and 7 report the same six groups. Each enters once. In [S8](https://doi.org/10.1038/s41598-025-15531-6), the abstract identifies the lowest group value in Table 4. Its influence is visible in the comparison with S6 alone. [Examine the five sources and reconstruct the calculation](docs/hydraulic-conductivity.md).

## Use MICP Atlas

[**Download the portable Windows edition**](https://github.com/caoqianglab/MICP-Atlas/releases/download/v2.1.1/MICP-Atlas-2.1.1-Windows-x64.zip) and extract the complete folder. Double-click **Start MICP Atlas.cmd**. The package includes Python and opens in the local browser.

| Research task | Where to begin |
| --- | --- |
| Start from one question or a table of measurements | [Open a project and review the first measurements](docs/guide.md) |
| Locate the reported value and check its meaning | [Literature retrieval](docs/retrieval.md) · [MICP terminology and unit checks](docs/reference.md) |
| Select individual studies and compare estimates | [Source selection](docs/screening.md) · [Analysis and equations](docs/analysis.md) |
| Share a calculation with a collaborator | [Project archives and restoration](docs/workspace.md) · [Verification in Python and R](docs/analysis.md#export-and-independent-verification) |
| Run from source or verify the distribution | [Technical setup](docs/setup.md) · [Release files and checksums](https://github.com/caoqianglab/MICP-Atlas/releases/tag/v2.1.1) · [Attribution](NOTICE.md) |

**From a change in the estimate, follow the evidence back to the study, the group and the exact place where the value was reported.**

## License and citation

MICP Atlas is distributed under the [MIT License](LICENSE). Commercial use, modification and redistribution are permitted. Copies or substantial portions of the software must retain the copyright and permission notices. The [source and distribution notes](NOTICE.md) identify third-party software and data and their respective terms.

If you use MICP Atlas in research, we welcome a citation to the version you used. Citation is voluntary. [Citation metadata](CITATION.cff) is available for reference managers.

> caoqianglab. (2026). *MICP Atlas* (Version 2.1.1) [Computer software]. GitHub. https://github.com/caoqianglab/MICP-Atlas/releases/tag/v2.1.1
