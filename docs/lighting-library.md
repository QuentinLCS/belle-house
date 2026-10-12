# Lighting library — 29 September 2026

A menu of options, not a recipe applied to every perfume. Keep one coherent palette within a set while varying lighting geometry, hardness, shadow and reflection. No exhaustive list of every possible combination is possible; these 30 starting points cover the useful families. Selection remains fragrance-specific, with original product/material evidence and recent-set comparison.

## Turning one option into a prompt that changes the image — 1 October 2026

The week audit (`outputs/week-2026-10-05-diversity-audit/report.md`) found many briefs that named hard, negative-fill or mixed-colour light, while the images kept a neutral upper-left key or broad soft daylight. Naming more effects does not fix that. In a `scene-contract-r3`:

1. **Choose one setup** from this table and set `lighting.light_setup` to its typed family. A second source is subordinate, never a second effect.
2. **Write the `dominant_effect` as a physical arrangement:** source, direction, size and what it falls on. For example: "a small warm lamp camera-right rakes across the folded garment".
3. **List 2–4 `visible_consequences`,** the things the viewer will see. For example: the shadow direction and length, the rim on one shoulder only, a bounded window reflection, the dark side of the bottle, the colour of the shadow region. These are also what visual QA must find in the actual master.
4. **Set a `fill_limit`,** such as "shadow side two stops below key". Unlimited fill is what flattens every setup into the same soft packshot.
5. **Let the product reference supply identity only.** Its white-background packshot lighting must not enter the scene; clear regions show this scene's background.

Soft, high-key and coastal light remain valid choices. The aim is that the chosen light visibly shapes contrast, form, shadows and reflections, not that every photograph becomes dramatic. Across the week, a repeated `light_setup` with the same support/pose/viewpoint needs a typed reason (see `scripts/image_set_direction.py`).

Current r124 (12 October 2026): choose each photograph's `light_setup` and key colour for it and its set, listing the key source first in `lighting.sources`. Neutral, cool, warm, coloured and mixed light are all valid, with no quota; warm is a choice, not a house default, even in studios. `lighting-choice-r1` puts that setup and colour in the prompt, e.g. `- Light: hard raking, cool blue-grey; backdrop/surfaces/props palette: …`, so the creative original's light is adapted, not copied.

## Lines, shafts and reflections

A beam seen from the side in air needs scattering from haze, mist or particles. For a clean premium look use very light atmosphere behind the bottle, a directional source, and shadow edges to shape the shaft. Thick smoke is unnecessary. A strip of light projected onto a surface, a window-blind shadow, or a narrow softbox reflection on glass needs no atmospheric haze. Do not make light behave like a solid luminous ribbon. Keep labels clear.

Source: [Rosco — Let Your Camera See the Light](https://spectrum.rosco.com/index.php/2013/06/let-your-camera-see-the-light). This is physical guidance; it does not prove the supplied reference was photographed rather than rendered.

## Thirty options

| ID | Lighting direction | Appearance and useful application | Physical constraint |
|---|---|---|---|
| 01 | Narrow shaft through fine haze | Atmospheric diagonal beam, nocturnal or mysterious context | Directional source; fine scattering; no label veil |
| 02 | Slit projected onto stone | Crisp luminous band across a dark setting | Surface receives the light; no smoke needed |
| 03 | Window/blind shadows | Graphic stripes, architectural context | Shadow geometry follows surfaces, not a flat overlay |
| 04 | Dappled foliage | Irregular botanical shadows, green scents | Believable leaf scale; avoid repeating patterns |
| 05 | Lace or perforated-screen shadows | Delicate patterned editorial scene | Keep busy shadows off essential lettering |
| 06 | Raking hard sidelight | Reveals rough stone, bark and embossed edges | One coherent hard shadow direction |
| 07 | Broad soft window | Quiet, tactile petals and glass | Broad reflection and gradual shadow transition |
| 08 | Soft light with strong negative fill | Sculptural dark side without theatrical beams | Darkness comes from reduced fill, not black paint |
| 09 | High-key diffuse daylight | Airy fresh/musky mood, pale backdrop | Retain cap, glass edges and subtle contact shadow |
| 10 | Overcast outdoor daylight | Credible gardens/forest, restrained colour | No unexplained warm sunbeam in cloudy scene |
| 11 | Open shade with distant sun | Cool quiet bottle, selectively warm background | Bottle illumination must match its shaded position |
| 12 | Low morning sidelight | Long soft-warm directional mood | Use selectively; not the default for all fragrances |
| 13 | Late-afternoon hard sun | Strong shadows and warm material | Limit orange grading and artificial bloom |
| 14 | Blue-hour ambient | Muted cool dusk with gentle separation | Preserve natural liquid and label colour |
| 15 | Moonlight-inspired edge | Cool silver upper/rear light, deep shadow | Cinematic interpretation; moonlight need not be saturated blue |
| 16 | Warm practical + cool ambient | Window/lamp warmth in a cool night setting | Each colour should have a plausible source |
| 17 | Single rear rim | Narrow contour on dark bottle | Opaque body stays opaque; neutral fill for label |
| 18 | Two asymmetrical rim lights | Distinct edges and controlled depth | Avoid identical glowing outline all around |
| 19 | Backlit translucent glass | Liquid tint, transmitted scenery and edges | Only on supported transparent materials |
| 20 | Bright background, dark edge glass | Delicate outlined clear bottle | Black flags reflected at edges; no invented opacity |
| 21 | Dark background, bright edge glass | Jewel-like glass outline | Controlled strip reflections rather than halo |
| 22 | Overhead spotlight pool | Graphic flatlay with local falloff | Pool and shadow respond to object height |
| 23 | Feathered softbox gradient | Smooth broad reflection on black lacquer | Reflection belongs to surface curvature |
| 24 | Restrained two-colour cross-light | Burgundy/blue, amber/teal or palette-specific | Neutral front-label light; no arbitrary rainbow |
| 25 | Coloured background with neutral bottle | Rich colour while identity stays accurate | Separate subject and background light spill |
| 26 | Water caustics on a surface | Rippling patterns for aquatic freshness | Water/glass path must explain patterns; not universal glitter |
| 27 | Prism/refraction accent | Small spectral edge in crystal/citrus scene | Keep spectral accent away from label; restrained use |
| 28 | Mirror-bounced hard light | Unexpected secondary highlight or angular pool | Reflected source explains second shadow direction |
| 29 | Warm flickering reflection | Ember/candle mood for smoky/amber directions | Keep fire editorial, not a claim of an ingredient |
| 30 | Moving light sweep (video) | Gradual edge-to-label reveal while camera moves | Final approximately one second remains continuously readable |

The applications above are editorial proposals, not verified scent-category membership. Do not assign by marketing gender or reuse one recipe across every set. Select a dominant setup and at most a few supporting lights; more sources is not automatically better.

## Inspected inspiration

Six actual still images cached and visually inspected in `references/lighting-20260929/inventory.json`:

- Denis Robinson, Hello Klean underwater flatlay: water distorts the product as well as modulating light; useful physical reminder, not suitable to distort our payoff label.
- Denis Robinson, Le Labo Vetiver 46: soft glass illumination, restrained teal, modest reflection and clean edge separation.
- Denis Robinson, Jo Malone Scarlet Poppy: wide diagonal surface-light bands and a long shadow with red transmitted colour. **The clearest no-smoke alternative to airborne beams.**
- Denis Robinson, Tom Ford Ombré Leather: very dark cool-toned bottle with selective soft highlights. Darkness without theatrical fog.
- Martin Botvidsson / Profoto, Armani Eau de Cèdre: constructed woodland with separate back, bottle and top lights. Deep real foreground occlusion and imperfect branches; use the method, not another mandatory golden forest.
- Hal Morey via Rosco, Grand Central: clearly shaped airborne shafts; architecture demonstrates scattering and shadow geometry.

Sources:
- [Denis Robinson original product portfolio](https://www.denisrobinson.com/product-photography-studio-london)
- [Martin Botvidsson perfume setup, Profoto](https://www.profoto.com/us/en/still-photography/tips-tricks/how-to-photograph-a-perfume-bottle-like-a-pro/ImportedBlogPage)
- [Rosco atmospheric light explanation](https://spectrum.rosco.com/index.php/2013/06/let-your-camera-see-the-light)

Additional written lighting references, **not marked media-reviewed**:
- [Tony Wang / broncolor Petunia](https://broncolor.swiss/news/tony-wang-petunia-perfume-shooting): projection and cool fill; media fetch timed out, no repeated retry.


Public research references establish neither republication permission nor model-input permission. No downloaded portfolio image was passed to the Coco Noir generation model. The user-supplied image was used as lighting inspiration; exact official bottle evidence remained the geometry source.

## Brief and QA contract

Before generation: bind shared palette, three distinct poses, lighting setup for each role, optional atmosphere with physical reason, background depth/scale, reference IDs and recent repetition check. Log any intentional repeated setup.

After generation: inspect sources at native detail and the actual crop families. Check readable lettering, plausible opaque/transmissive material, contact shadows, reflection direction, realistic botanical scale, believable depth and texture. Compare the set as a whole and against recent sets. Prompt declarations alone never prove success. Landscape realism review must identify concrete flaws, not merely append "8K, DSLR, photorealistic".

## Neon, hidden sources and material-coloured shadows — user clarification

Extend the menu beyond lamp direction. Record where each source lives in the scene and what it illuminates:

31. Visible coloured neon/LED tubes in the background, reflected naturally along curved or flat glass.
32. Hidden coloured tubes behind a rock, botanical arrangement or architectural panel: only spill, rim and local background glow visible.
33. Two coloured sources from different sides with unequal strength, plus a restrained neutral label light.
34. A light behind a cut-out wall or slit in scenery, projecting a controlled opening and coherent shadows.
35. A rear pool or halo on the backdrop, partially blocked by bottle silhouette, without making the bottle emit light.
36. Coloured light reflected from a wet surface or mirror; preserve the geometry and source colour in the reflection.
37. A long bottle shadow as the composition's main graphic element; variable length according to light height.
38. Transmitted tinted-glass/liquid light within or beside the bottle shadow, including concentrated caustic patches where supported.
39. Multiple coloured shadows from multiple sources: where one source is blocked, remaining light determines the shadow colour. This is different from colour transmitted through glass.
40. Very restrained moving practical/neon reflections for video, with no distracting flicker or loss of the final readable second.

**Material rule:** a translucent coloured bottle or tinted liquid may filter light and colour the receiving surface. The result depends on illumination, tint, thickness, liquid level, refraction, opaque labels/cap and the receiving surface. Do not simply paint its entire shadow the bottle colour. The label and cap can retain darker silhouettes; dense glass/liquid can attenuate light strongly. Opaque lacquered black Coco Noir must not cast a gold transmitted caustic just because its frame is gold. Coloured reflections from external lights are still possible on opaque surfaces. Verify material behaviour from exact-product references and save unknowns.

Future briefs must describe the source positions, visible/hidden status, colour and relative dominance, plus shadow/transmission/reflection behaviour. Keep one shared palette without requiring one repeated setup. A neon look is an optional editorial choice, not the next universal template.

## Expanded inspected references

Seven additional complete images are inspected and recorded with source URLs and hashes in `references/lighting-20260929/expanded-inventory.json` (13 inspected references in total). Incomplete downloads remain explicitly ineligible.

- [Chris Howlett cosmetics portfolio](https://www.howlettphoto.com/cosmetics-fragrance-photography-services): red, magenta and green luminous trails, reflected foreground and controlled product visibility. Neon-like appearance is observed; the exact capture technique is not established.
- [Josh Caudwell original portfolio](https://www.joshcaudwell.com/): five inspected examples cover cool nocturnal editorial colour, broad soft white lighting, Creed backlit atmosphere, Atelier des Ors amber transmission and Chabaud projected geometric light/refraction. The fantasy landscape is a colour reference, not a photographic-realism benchmark.
- [Lindsay Adler / Profoto](https://www.profoto.com/gb/en/still-photography/tips-tricks/fiery-effects-with-smoke-and-gels/ImportedBlogPage): inspected portrait demonstrating multiple coloured rim/background sources illuminating smoke; technical lighting inspiration, not a perfume composition.

Use `templates/image-lighting-plan.json` to record source positions, visible/hidden lights, relative dominance, material transmission and shadow behaviour. Choose references deliberately per perfume; do not apply all effects together.

## Bound scene lighting and reference checks — 29 September 2026
Before every new or changed photo master, save a scene-contract.json with exact product and crop-guide hashes, inspected research reference hashes and a specific lesson applied, saved prompt hash, shared palette, context rationale, light positions/visibility/colour/dominance, hardness, fill, atmosphere, reflections and material transmission/shadow behaviour. From 1 October 2026 (scene-contract-r3) run `scripts/image_request.py prepare` on the contract, generate from exactly its compiled prompt and ordered product inputs, then `bind` the actual master; composition specs carry each master's `generation_binding`, and the compositor checks every per-asset contract, the scent-card `notes_source` master and each pairing master against that chain before deriving anything. (Correction: until 1 October the renderer validated only a top-level `scene_contract`, so the per-asset r2 contracts used in production were never checked.) Research references remain research-only unless model-input permission is established. Never send portfolio references by default.
Evaluate the generated result separately: compare intended versus observed light, grounded support, glass versus opaque parts, natural scale and depth, label fidelity, palette continuity, and all seven actual crops. A declared plan is not visual proof. Retained studio/third masters keep their own historical evidence; a new hero does not retroactively change their brief. If a master cannot preserve the bottle in every crop, regenerate the master with a smaller central subject; never shrink the protected bounds to pass, add bars or crop a bottle secretly. Save rejected attempts and reasons.
