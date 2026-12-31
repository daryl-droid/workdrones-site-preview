# Work Drones website preview

A static, noindex preview published with GitHub Pages.

## Change brand and product names

Edit only **js/config.js**:

- BRAND_NAME: short brand name
- COMPANY_NAME: full company name
- PRODUCT_NAME: product name
- PRODUCT_LINE: product line, for example KF
- MANUFACTURER: manufacturer
- CONTACT_EMAIL: general contact email
- DEALER_NAME and DEALER_EMAIL: the listed Alberta dealer

Keep the object as valid JSON (double quotes, no trailing comma).

Publish the changed config file and every page applies the new values when JavaScript loads. Then run:

    python3 build.py

Commit the regenerated HTML files as well. This updates the static fallback text for visitors without JavaScript.

If the product is later presented entirely as the company's own product, review the sentences in build.py that describe the relationship with the manufacturer. The About page photo also shows the manufacturer's physical marking. File names such as kf-150pro.html remain unchanged so existing links continue to work.

## English and Simplified Chinese

English pages are generated in the repository root. Simplified Chinese pages are generated in **zh/**. Both versions use the same single configuration file, **js/config.js**. Top-level values apply to English; the **zh** object supplies the corresponding Simplified Chinese values. If a key is omitted from **zh**, the top-level value is used.

Running **python3 build.py** builds both languages. Chinese translations are stored in **translations/zh.json**, keyed by the original English text. If you add or change English text in **build.py**, add or update its Chinese translation there. The build stops and reports any missing translation.

Each page has an EN / 中文 switch linking to the same page in the other language.

## Edit page content

Page templates are in build.py. Edit that file and run python3 build.py. Use tokens such as {{BRAND_NAME}}, {{PRODUCT_NAME}}, and {{MANUFACTURER}} for configurable names. Do not edit the generated HTML directly, because the next build overwrites it.

## Publish

The site needs no package installation. GitHub Pages serves the main branch from the repository root. See SOURCES.md for media and specification sources.

## Pages

The site includes knowledge.html (Knowledge Hub), reached from the main navigation. Its category summaries are defined in build.py. Contact links to contact.html can preselect an inquiry with ?interest=sales or ?interest=quote.
