# Origin: request for a supported integration path

Status: **draft, not sent**. Public-source check: 27 December 2026.

A bounded search for an official Inateck Origin API and for VCS-Z4-22S API/OCPP
documentation did not identify a usable official integration specification.
This is not evidence that no API exists. A matching model name on another
supplier's site does not establish protocol support on this Inateck variant.
The [App Store listing](https://apps.apple.com/iq/app/inateck-origin/id6740313780)
describes the consumer app, not an external API; its full
page could not be retrieved during this check. No app archives, private account
data or device traffic were accessed for this research.

The [official general contact page](https://inateck.com/pages/contact) lists
`support@inateck.com`. Responsibility for this charger/Origin integration has
not been confirmed; the request should first be routed to the appropriate team.

## Proposed message

**To:** support@inateck.com

**Subject:** Supported Home Assistant integration for Inateck Origin / VCS-Z4-22S

Hello Inateck team,

We are developing an independent open-source Home Assistant integration for the
Inateck VCS-Z4-22S charger used with the inateck Origin app. The initial public
scope is read-only status and measurements. The project is available at:
https://github.com/zoid1988/ha-inateck-wallbox

Could you forward this to the team responsible for Origin and EV chargers and
confirm the following?

1. Is there a documented API or SDK that charger owners may use to access their
   own device from a third-party integration? Please provide the documentation
   and any required client-registration process.
2. What is the supported user-authentication flow, including renewal and
   revocation? We need a clean setup path using credentials or authorizations
   intended for external clients, without extracting material from the mobile app.
3. Which read-only measurements and status values are available for this exact
   model, and what are their units and update limits? In particular, how are
   session energy and accumulated energy defined?
4. Is there an owner-supported local/Bluetooth interface and documented initial
   setup process suitable for an ESPHome bridge?
5. Does this exact model/firmware variant support a user-configurable OCPP
   connection? If so, which version and where is its configuration documented?
   We are not assuming support based on other products with similar names.
6. May an independent open-source integration use and document the supported
   interface, and are there licensing, attribution or rate-limit requirements?

If the interface is not public, please let us know whether a supported developer
program or another documented access route is available. We are not requesting
manufacturer-wide keys, private app internals or another user's account data.

Thank you.

## How an answer changes the plan

An answer with a supported authentication/setup specification is input for A2,
not an automatic acceptance. Review compatibility and implement only the agreed
read-only path, then verify a clean first setup. B1/B2 still require hardware.
An OCPP answer would require an explicit scope decision before development;
this draft does not introduce another transport or new implementation work.
Without actionable documentation, A2 remains blocked. Repeated searches,
unrelated features or more synthetic tests do not clear that prerequisite.
