## Seasonal association adoption (row 88) — 19 October 2026

`scripts/catalog_association_adoption.py` is a single-use root route for the reviewed proposals of row 88 (`2026-10-16-evening`). `dry-run` re-proves the pinned proposals, evidence, reviews, originals, the workbook row (assigned to Quentin) and the configured source file, then computes the change in memory and writes nothing. `apply` holds the category-roundups lock and writes through two orchestrator-only additive operations in `state_patch.py`: it appends three inactive candidate-hold presentations and one historical job on Hermès Ambre Narguilé to the catalog, then one `source_supplements` entry to the full schedule intake, reads both back and writes an immutable receipt in `data/state/catalog-association-adoptions/`. `bottle_library.coverage` checks supplement products exactly like intake products. A rerun after an interrupted intake write completes it; any other partial or foreign state holds.

Exit code 2 (`held`) means the run stopped before it changed the catalog, the intake or the receipt; a `state_patch` journal intent or backup may still exist. Exit code 3 (`partial`) means the run changed a document and then failed: it reports the actual state of each document and the receipt. Rerun the same `apply` command: it resumes from the bytes on disk, or holds when they are neither pinned nor exactly adopted. The receipt path is checked before any write; a symlinked (dangling included), hard-linked or non-regular receipt holds and is never replayed. A view attributed to the brand cannot come from a forum or marketplace host. The R2 proposals re-attribute the Afternoon Swim Reddit/postimg seller photograph to an unknown forum photographer.

Nothing becomes active, categorised or cutout-ready, so collection eligibility is unchanged. The intake's `checked_at`, source and summary stay as they are: the supplement is not a full-schedule refresh. Collection layout, counts and planning checks are unchanged.

## Complete schedule inventory and element matching — 29 September 2026

`data/state/full-perfumes-schedule-intake.json` binds the full read-only Posting Schedule to exact catalog IDs, including future rows and every perfume in compound cells. Refresh it during source intake; preserve the last successful inventory on read errors. Ambiguous brand/family labels retain their original wording and explicit editorial resolutions, never a stock claim. `bottle_library.coverage` checks each resolved product, so one asset cannot satisfy a multi-product row by sharing its job ID. The once-per-minute uploader reads this cache and never researches or writes the workbook.

Matching uses every resolved schedule candidate irrespective of cutout availability. `data/state/element-matches.json` keeps source-backed scent facts, qualitative comparative judgments, rationale and exact variant caveats; the ordinal creative judgments are not scent percentages or measured efficacy. Only then obtain missing assets and compose the selected eight.

The explicitly requested five-element launch series uses `scent_categories.py plan-elements --spec PATH`, with an immutable full-candidate review, five exact eight-product selections and a finite library-release authorization. It is not a schedule change. All candidates need QA-ready reconciled library bottles; actual layout QA is still required before the existing desktop worker delivers to the shared-question folder. Normal future cadence remains one themed collection weekly.

# Category catalog — 70 options

16 existing scent families and 54 themes read from 10 public fragrance.poetry carousels. Metrics checked 28 September 2026. Rounded likes describe the whole carousel; views were unavailable. These are the most-liked within this convenience sample, not a global ranking or a per-theme performance measurement. Different post ages limit comparison.

## Observed source comparison

| Source | Visible likes | Date | Themes |
|---|---:|---|---|
| [fragrance.poetry](https://www.instagram.com/p/DcyS6Y9gFkb/) | 6.7K | 2026-09-02 | Femme Fatale, Black Widow, Belle Dame, Goddess, Libertine |
| [fragrance.poetry](https://www.instagram.com/p/DYrqZzmiPsm/) | 6K | 2026-05-23 | Forest Angel, Fire Angel, Storm Angel, Ice Angel, Mist Angel |
| [fragrance.poetry](https://www.instagram.com/p/Db-ytZYCHSy/) | 5.8K | 2026-08-13 | Office Siren, Devil’s Lawyer, Mad Surgeon, Brutalist Dreamer, Silhouette Architect, Noir Detective |
| [fragrance.poetry](https://www.instagram.com/p/DdG5ZiQADb6/) | 4.6K | 2026-09-10 | Gothic Autumn, The Last Harvest, Old Library, Witch’s Cottage, Quiet Cemetery |
| [fragrance.poetry](https://www.instagram.com/p/DcV-vT6DaBY/) | 3.2K | 2026-08-22 | Princess, Geisha, Poet, Monarch, Monk |
| [fragrance.poetry](https://www.instagram.com/p/DdjYaRwgHUR/) | 2K | 2026-09-21 | INTP, INTJ, INFJ, INFP, ISTJ, ISFJ, ISFP |
| [fragrance.poetry](https://www.instagram.com/p/DbawdxviH1W/) | 2K | 2026-07-30 | 1920, 1930, 1940, 1950, 1960, 1970, 1980, 1990 |
| [fragrance.poetry](https://www.instagram.com/p/DbsxqrLjf2M/) | 1.8K | 2026-08-06 | Sherlock Holmes, Michael Corleone, Bruce Wayne, Patrick Bateman, James Bond |
| [fragrance.poetry](https://www.instagram.com/p/DdWWPD6ADws/) | 1.7K | 2026-09-16 | Forbidden, Hypnotic, Pure, Blasphemous |
| [fragrance.poetry](https://www.instagram.com/p/DdwGeVngMgM/) | 1K | 2026-09-26 | Angel, Nymph, Phoenix, Medusa |

## Complete category list

| Category | Printed Vietnamese title | Type | Source |
|---|---|---|---|
| Sweet | NGỌT NGÀO | scent_family | Existing scent taxonomy; no performance claim |
| Spicy | CAY ẤM | scent_family | Existing scent taxonomy; no performance claim |
| Floral | HƯƠNG HOA | scent_family | Existing scent taxonomy; no performance claim |
| Fresh | TƯƠI MÁT | scent_family | Existing scent taxonomy; no performance claim |
| Woody | HƯƠNG GỖ | scent_family | Existing scent taxonomy; no performance claim |
| Citrus | CAM CHANH | scent_family | Existing scent taxonomy; no performance claim |
| Fruity | HƯƠNG TRÁI CÂY | scent_family | Existing scent taxonomy; no performance claim |
| Aromatic | THẢO MỘC | scent_family | Existing scent taxonomy; no performance claim |
| Amber | HỔ PHÁCH | scent_family | Existing scent taxonomy; no performance claim |
| Musky | XẠ HƯƠNG | scent_family | Existing scent taxonomy; no performance claim |
| Powdery | PHẤN MỊN | scent_family | Existing scent taxonomy; no performance claim |
| Gourmand | HƯƠNG BÁNH KẸO | scent_family | Existing scent taxonomy; no performance claim |
| Leathery | HƯƠNG DA THUỘC | scent_family | Existing scent taxonomy; no performance claim |
| Aquatic | HƯƠNG NƯỚC | scent_family | Existing scent taxonomy; no performance claim |
| Smoky | HƯƠNG KHÓI | scent_family | Existing scent taxonomy; no performance claim |
| Green | XANH MÁT | scent_family | Existing scent taxonomy; no performance claim |
| Forest Angel | THIÊN THẦN RỪNG | editorial_theme | [Source](https://www.instagram.com/p/DYrqZzmiPsm/) |
| Fire Angel | THIÊN THẦN LỬA | editorial_theme | [Source](https://www.instagram.com/p/DYrqZzmiPsm/) |
| Storm Angel | THIÊN THẦN GIÔNG BÃO | editorial_theme | [Source](https://www.instagram.com/p/DYrqZzmiPsm/) |
| Ice Angel | THIÊN THẦN BĂNG | editorial_theme | [Source](https://www.instagram.com/p/DYrqZzmiPsm/) |
| Angel | THIÊN THẦN | editorial_theme | [Source](https://www.instagram.com/p/DdwGeVngMgM/) |
| Nymph | NÀNG TIÊN RỪNG | editorial_theme | [Source](https://www.instagram.com/p/DdwGeVngMgM/) |
| Phoenix | PHƯỢNG HOÀNG | editorial_theme | [Source](https://www.instagram.com/p/DdwGeVngMgM/) |
| Medusa | MEDUSA | editorial_theme | [Source](https://www.instagram.com/p/DdwGeVngMgM/) |
| INTP | INTP | editorial_theme | [Source](https://www.instagram.com/p/DdjYaRwgHUR/) |
| INTJ | INTJ | editorial_theme | [Source](https://www.instagram.com/p/DdjYaRwgHUR/) |
| INFJ | INFJ | editorial_theme | [Source](https://www.instagram.com/p/DdjYaRwgHUR/) |
| INFP | INFP | editorial_theme | [Source](https://www.instagram.com/p/DdjYaRwgHUR/) |
| ISTJ | ISTJ | editorial_theme | [Source](https://www.instagram.com/p/DdjYaRwgHUR/) |
| ISFJ | ISFJ | editorial_theme | [Source](https://www.instagram.com/p/DdjYaRwgHUR/) |
| ISFP | ISFP | editorial_theme | [Source](https://www.instagram.com/p/DdjYaRwgHUR/) |
| Forbidden | CẤM KỴ | editorial_theme | [Source](https://www.instagram.com/p/DdWWPD6ADws/) |
| Hypnotic | MÊ HOẶC | editorial_theme | [Source](https://www.instagram.com/p/DdWWPD6ADws/) |
| Pure | THUẦN KHIẾT | editorial_theme | [Source](https://www.instagram.com/p/DdWWPD6ADws/) |
| Blasphemous | PHÁ CÁCH | editorial_theme | [Source](https://www.instagram.com/p/DdWWPD6ADws/) |
| Gothic Autumn | THU GOTHIC | editorial_theme | [Source](https://www.instagram.com/p/DdG5ZiQADb6/) |
| The Last Harvest | MÙA GẶT CUỐI | editorial_theme | [Source](https://www.instagram.com/p/DdG5ZiQADb6/) |
| Old Library | THƯ VIỆN CỔ | editorial_theme | [Source](https://www.instagram.com/p/DdG5ZiQADb6/) |
| Witch’s Cottage | NGÔI NHÀ PHÙ THỦY | editorial_theme | [Source](https://www.instagram.com/p/DdG5ZiQADb6/) |
| Quiet Cemetery | NGHĨA TRANG TĨNH LẶNG | editorial_theme | [Source](https://www.instagram.com/p/DdG5ZiQADb6/) |
| Femme Fatale | QUYẾN RŨ BÍ ẨN | editorial_theme | [Source](https://www.instagram.com/p/DcyS6Y9gFkb/) |
| Black Widow | GÓA PHỤ ĐEN | editorial_theme | [Source](https://www.instagram.com/p/DcyS6Y9gFkb/) |
| Belle Dame | QUÝ CÔ KIỀU DIỄM | editorial_theme | [Source](https://www.instagram.com/p/DcyS6Y9gFkb/) |
| Goddess | NỮ THẦN | editorial_theme | [Source](https://www.instagram.com/p/DcyS6Y9gFkb/) |
| Libertine | PHÓNG KHOÁNG | editorial_theme | [Source](https://www.instagram.com/p/DcyS6Y9gFkb/) |
| Princess | CÔNG CHÚA | editorial_theme | [Source](https://www.instagram.com/p/DcV-vT6DaBY/) |
| Geisha | GEISHA | editorial_theme | [Source](https://www.instagram.com/p/DcV-vT6DaBY/) |
| Poet | THI SĨ | editorial_theme | [Source](https://www.instagram.com/p/DcV-vT6DaBY/) |
| Monarch | VƯƠNG GIẢ | editorial_theme | [Source](https://www.instagram.com/p/DcV-vT6DaBY/) |
| Monk | THIỀN TĨNH | editorial_theme | [Source](https://www.instagram.com/p/DcV-vT6DaBY/) |
| Office Siren | NÀNG THƠ CÔNG SỞ | editorial_theme | [Source](https://www.instagram.com/p/Db-ytZYCHSy/) |
| Devil’s Lawyer | LUẬT SƯ BÓNG TỐI | editorial_theme | [Source](https://www.instagram.com/p/Db-ytZYCHSy/) |
| Mad Surgeon | BÁC SĨ LẬP DỊ | editorial_theme | [Source](https://www.instagram.com/p/Db-ytZYCHSy/) |
| Brutalist Dreamer | GIẤC MƠ BÊ TÔNG | editorial_theme | [Source](https://www.instagram.com/p/Db-ytZYCHSy/) |
| Silhouette Architect | KIẾN TRÚC SƯ ĐƯỜNG NÉT | editorial_theme | [Source](https://www.instagram.com/p/Db-ytZYCHSy/) |
| Noir Detective | THÁM TỬ NOIR | editorial_theme | [Source](https://www.instagram.com/p/Db-ytZYCHSy/) |
| Sherlock Holmes | SHERLOCK HOLMES | editorial_theme | [Source](https://www.instagram.com/p/DbsxqrLjf2M/) |
| Michael Corleone | MICHAEL CORLEONE | editorial_theme | [Source](https://www.instagram.com/p/DbsxqrLjf2M/) |
| Bruce Wayne | BRUCE WAYNE | editorial_theme | [Source](https://www.instagram.com/p/DbsxqrLjf2M/) |
| Patrick Bateman | PATRICK BATEMAN | editorial_theme | [Source](https://www.instagram.com/p/DbsxqrLjf2M/) |
| James Bond | JAMES BOND | editorial_theme | [Source](https://www.instagram.com/p/DbsxqrLjf2M/) |
| 1920 | THẬP NIÊN 1920 | editorial_theme | [Source](https://www.instagram.com/p/DbawdxviH1W/) |
| 1930 | THẬP NIÊN 1930 | editorial_theme | [Source](https://www.instagram.com/p/DbawdxviH1W/) |
| 1940 | THẬP NIÊN 1940 | editorial_theme | [Source](https://www.instagram.com/p/DbawdxviH1W/) |
| 1950 | THẬP NIÊN 1950 | editorial_theme | [Source](https://www.instagram.com/p/DbawdxviH1W/) |
| 1960 | THẬP NIÊN 1960 | editorial_theme | [Source](https://www.instagram.com/p/DbawdxviH1W/) |
| 1970 | THẬP NIÊN 1970 | editorial_theme | [Source](https://www.instagram.com/p/DbawdxviH1W/) |
| 1980 | THẬP NIÊN 1980 | editorial_theme | [Source](https://www.instagram.com/p/DbawdxviH1W/) |
| 1990 | THẬP NIÊN 1990 | editorial_theme | [Source](https://www.instagram.com/p/DbawdxviH1W/) |
| Mist Angel | THIÊN THẦN SƯƠNG | editorial_theme | [Source](https://www.instagram.com/p/DYrqZzmiPsm/) |

Square is the canonical eight-bottle/four-mood composition. Real product assignments are pending research and cutout QA. The local demonstration deliberately randomizes sample bottles; never treat its combinations as scent recommendations.
