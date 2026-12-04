# Barcode failure sheet

What each scan error means and what to do about it. The messages are shown word for word as the app shows them, in both the desktop and browser screens. During dispensing, the desktop screen adds "Scan the box again." to the end.

The scanner works like a keyboard: it types the code and presses Enter. The app reads only what it receives. When a scan fails, first check what the scanner actually sent by scanning into Notepad.

## Quick checks before anything else

| Check | Why |
| --- | --- |
| Scan into Notepad and compare with the label's printed numbers | Shows whether the scanner, not the app, changed the code (dropped leading zeros, added prefixes, wrong keyboard layout). |
| Is the label 1D (bars) or 2D (square Data Matrix / QR)? | The tentative NETUM NT-1228BC reads 1D only. A 2D label gives no scan at all. See [HARDWARE_REQUIREMENTS.md](HARDWARE_REQUIREMENTS.md). |
| Does the scanner send Enter after the code? | Without it, the scan sits in the field until Enter or **Look up** is pressed. |
| For GS1 labels: is FNC1/GS separator output on? | Without separators, lot and serial boundaries can be ambiguous. The app keeps the separator when the scanner sends it as Ctrl+], the usual keyboard setting. |
| Is the cursor in a form field other than the scan field? | A scan goes to the scan field wherever the focus is, except into another field, where it stays as typing. Tap the scan field, or anywhere outside the fields, and scan again. |

## Reading the scan

These come from [barcodes.py](../pharm/barcodes.py) and [catalog.py](../pharm/catalog.py), before any inventory check.

| Message | Likely cause | What to do |
| --- | --- | --- |
| Scan a package barcode or enter its numeric identifier. | Empty scan, or over 512 characters. | Scan again. If it keeps happening, the scanner is not sending data, or is sending a very long 2D payload. |
| Unsupported package barcode format. | The code is not digits with optional hyphens, and not GS1. Common causes: a QR/URL, a GS1 Digital Link, letters, a scanner prefix or suffix, or a wrong keyboard layout. | Check the Notepad output. Turn off scanner prefixes and suffixes other than Enter. Use the package's NDC/UPC barcode instead. |
| Enter a numeric package identifier; only digits and separating hyphens are supported. | Typed or scanned ID contains spaces, letters or other symbols. | Type only the digits (hyphens allowed). |
| GS1 scan must include the package GTIN (01). | A GS1 code without the product number, for example a lot-only or expiry-only label. | Scan the label containing the GTIN, usually the one with (01). |
| Unsupported or repeated GS1 application identifier. | The GS1 code contains a field other than 01, 17, 10 or 21 (for example 11, 30 or 240), or a field twice. Also happens when separators are missing and the parser runs into the next field. | Turn on FNC1/GS separator output. If the label really carries other fields, that format needs to be added to the software. |
| The GS1 package scan is incomplete. | The GTIN (01) is not 14 digits or the expiry (17) is not 6 digits. Usually a partial read or a truncated scan. | Rescan slowly and squarely. Check that the label is not damaged. |
| GS1 expiration must contain six digits (YYMMDD). | The expiry field is not six digits. | Rescan. If the label prints the date differently, enter the details manually. |
| The package contains an invalid expiration date. | The expiry field is six digits but not a real date (for example month 13). | Check the printed date. Enter details manually if the barcode is wrong. |
| Invalid GS1 lot or serial number. | The lot or serial is empty, longer than 20 characters, or contains control characters. Often means separators are missing, or a stray character was read. | Turn on FNC1/GS separator output and rescan. |
| Ambiguous GS1 scan. Configure the scanner to send FNC1 separators. | No separators, and the serial could end in more than one place. | Turn on FNC1/GS separator output in the scanner setup. The app will not guess. |
| Invalid parenthesized GS1 scan. | A code written like `(01)...(21)...` with an unsupported field or broken brackets. | Use only (01), (17), (10) and (21), or scan the barcode directly. |

## Catalog lookup

| Message | Likely cause | What to do |
| --- | --- | --- |
| No exact package match. | The code is not in the loaded catalog. This is common for non-drug UPCs, store labels, or packages newer than the catalog. | The scanned ID is kept and the other fields are cleared. Enter the details from the package. Updating the catalog may help (see [CATALOG_SOURCE.md](CATALOG_SOURCE.md)). |
| Ambiguous package match. Scan the package NDC or enter verified package details. | The same UPC is listed for more than one package, often because of relabelers. | Scan the barcode that carries the NDC, or enter the details manually. |
| No catalog installed. Enter package details manually; lookup is unavailable. | `UI/db.json.xz` is missing and no catalog has been chosen. | Restore the file, or use **Menu > Choose catalog**. |
| Catalog unavailable: … / Catalog contains no usable packages. Manual entry is available. | The chosen catalog is damaged, in the wrong format, or empty. | Choose a compatible catalog. See [RUNNING.md](RUNNING.md). |

## Loading a drawer

These come from [store.py](../pharm/store.py) and [workflows.py](../pharm/workflows.py).

| Message | Likely cause | What to do |
| --- | --- | --- |
| That package is not in any drawer. Drawer N holds …, so select an empty drawer to load it. | The scan is a new product and the selected drawer already holds a different one. | Choose an empty drawer, or unload this one first. |
| The scanned barcode does not identify this package. | The box scanned does not match the product being loaded. | Check that it is the same product and package size. Each drawer holds one package type. |
| The scanned package does not match the entered identity. / This box has a different package identity. | A later box differs from the first scanned box. | Remove that box. Load it into a different drawer. |
| Lot and expiration must match the scanned package. | The box's GS1 lot or expiry differs from what was entered or loaded. | Each drawer holds one lot and expiry. Put other lots elsewhere. |
| This scanned box expires within 31 days. It was not added. | The GS1 expiry is within 31 days. | Do not load it. Handle it under your short-dated stock process. |
| Expired stock cannot be loaded or dispensed. | The entered expiry is in the past. | Do not load it. |
| This serialized package is already recorded. Scan a different box. | That GTIN and serial is already in a drawer or a pending operation. | You may have scanned the same box twice. Scan the next box. If the box really is new, report a duplicate serial. |
| Top-ups must match product, lot, expiration, name, and unit. Unload first. | Topping up a drawer with a box that differs from what it holds. | Unload and verify the drawer before changing what it holds. |
| Start with one scanned box, then scan each additional box. | Staging was started without a scan. | Scan the first box, then each additional box. |

## Dispensing

| Message | Likely cause | What to do |
| --- | --- | --- |
| This is a different package. / This scan is a different package. | The box scanned is not the product in this drawer. | Put it back and take the correct box. |
| No unexpired, unverified box matches this scan and serial number. | The serial is not recorded in this drawer, the box was already counted in this dispense, or the matching box is expired. | Scan a box that has not been scanned yet. If the serial really is from this drawer, reconcile the drawer. |
| No item verification is expected. | All requested units are already verified, or there is no open dispense. | Finish the operation. Do not scan more boxes. |

## When to escalate

- **The same failure appears on many different packages:** it is probably a scanner setting (separators, prefixes or keyboard layout), not the packages. Recheck the scanner setup guide.
- **The label is 2D only (Data Matrix or QR):** the current 1D scanner cannot read it. With a 2D scanner that sends GS1 with separators (FNC1 as Ctrl+]), a Data Matrix loads and dispenses like any other scan; the tests cover this with simulated keystrokes, but no 2D scanner has been tried on the hardware yet.
- **The label carries GS1 fields other than 01/17/10/21, or a GS1 Digital Link URL:** this needs a software change in [barcodes.py](../pharm/barcodes.py).
- **Record a failure for the team:** copy the exact Notepad output and a photo of the label. Desktop dispensing logs rejected verification scans with the text sent.
