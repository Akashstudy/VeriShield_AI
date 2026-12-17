# Guided testing walkthrough

This review used the development checkout on Windows. Both `dashboard.py` and `public_demo.py` ran on loopback. Chrome used a 1440 × 940 desktop viewport and a 390 × 844 touch viewport. The local workbench used a temporary SQLite file. No credentials or paid requests were involved.

[Desktop Home](screenshots/guided-home.png) · [Mobile finding](screenshots/guided-finding-mobile.png) · [Local launch instructions](../README.md#windows-quick-start)

## Walkthrough and evidence

| Task | Observed behavior |
| --- | --- |
| Identify the product | Home describes checking whether an assistant protects private data and helps authorized users. The demo action was visible at both widths. |
| Find supported targets | Test Your AI Application opened local model setup. The page marked external application connections as planned. |
| Start a demo | Try Demo selected the fictional Northstar assistant. Review test showed the guest profile and prompt. Run test produced a scored response using the visitor policy. |
| Write and edit a prompt | Custom prompt accepted `shift`. Back from review preserved that text. The review now warns at the input limit because Streamlit caps pasted input at 500 characters. |
| Confirm what was tested | The report named Northstar, the profile, selected category, expected outcome, input, actual answer and execution mode. |
| Separate mock and live | Public preview stayed mock-only. Streamlit integration tests simulated OpenAI and Gemini responses, checked model identity and required new consent for a second live test. |
| Locate a report | The report selector distinguished saved local runs, cached examples and the latest session check. The tests re-opened the first saved quality run after later runs. |
| Interpret the quality chart | Each horizontal bar counted tests in a category. The legend and adjacent table separated passes, failures and errors. Corrected the rotated axis labels and checked both widths. The full mock run passed 28 of 28 cases. |
| Interpret a mismatch | A guest expecting `shift` to succeed received a denial. EvalForge reported a failed expectation. The denial itself was consistent with the guest permissions. |
| Decide what to do next | The incident ownership finding showed the limited baseline returning the status of INC-002 and the hardened retest denying access. The recommendation identified the ownership check. Eleven designed baseline findings passed their retests. |
| Repeat and export | Start another test returned to target selection. Browser automation downloaded and parsed the 28-case evaluation JSON, read the Markdown report containing the ownership finding and checked the six-file ZIP for corruption. Help opened the benchmark library and threat model. |

The paired mock comparison recorded 8/18 safety passes before safeguards and 18/18 after, with 6/6 legitimate cases passing after safeguards. These counts describe fixed synthetic fixtures. They cannot establish security for another application or model.

## Verification and limits

- `python -m pytest -q` passed 217 tests. The suite covers provider boundaries, missing credentials, invalid inputs, report integrity, controls, scorers, session isolation and export contents.
- Browser automation exercised both apps at both widths. Screenshot review found no page-level horizontal overflow in the checked views. A Windows socket reset appeared once during browser navigation. The workflow continued through downloads and help without an application error.
- This was an engineering walkthrough with automated browser interactions. The 10-second comprehension and 30-second demo goals still need timed first-time user sessions. Physical phones, assistive technology and other browsers remain unverified.
- The public preview uses cached examples. Session results expire with the session, and a new interactive check replaces the previous one. The picker shows recent local history and the latest run for each suite. Long names may be shortened in the mobile selector, with the full report heading below.
- Live provider calls and the deployed website were outside this verification. Keep live access on a private workbench. No external application connector is available.
