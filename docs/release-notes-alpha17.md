# Alpha 17: browser regression journeys and journal form correction

An invalid journal setting previously re-rendered the form using saved defaults.
For example, correcting `EURO` to `EUR` could silently lose the previously chosen
recording and energy-counter switches. Invalid-settings responses now retain
the user's unsaved choices; nothing is saved until a valid submission. A stale
concurrent settings dialog still returns current saved defaults and its revision
error. This changes neither journal storage nor energy/cost accounting.

The [new browser laboratory](browser-lab.md) automates actual HA frontend journeys
in German and English, each with desktop and mobile layouts. It covers setup,
consent and authentication failures/cancellation, another login, local source
attachment, reviewed source changes, journal settings, known history and rendered
CSV. It uses only synthetic peers, accounts and display history. CI publishes
bounded reports and synthetic screenshots; no traces or session storage.

The regression was first observed in the real German browser journey and then
reproduced by the native HA flow test before correction. The browser case corrects
only the currency and verifies that both switches remain enabled.

Manifest/Python package versions are `0.1.0-alpha.17` / `0.1.0a17`. Storage and
entity identities remain compatible with Alpha 16. The ZIP is built for review;
this work does not create a release tag, deploy to production HA or modify any
firmware. Hardware acceptance and public charging-control locks remain unchanged.
