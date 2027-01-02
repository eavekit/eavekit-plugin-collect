<img src="docs/banner.svg" width="100%" alt="Submissions: people who want to help can hand things over with peace of mind">

# Submissions

[简体中文](README.md) | English

[![Version](https://img.shields.io/github/v/release/eavekit/eavekit-plugin-collect?label=Version)](https://github.com/eavekit/eavekit-plugin-collect/releases/latest)
[![Tests](https://img.shields.io/github/actions/workflow/status/eavekit/eavekit-plugin-collect/check.yml?event=pull_request&label=Tests)](https://github.com/eavekit/eavekit-plugin-collect/actions/workflows/check.yml)
[![Framework](https://img.shields.io/badge/dynamic/regex?url=https%3A%2F%2Fraw.githubusercontent.com%2Feavekit%2Feavekit-plugin-collect%2Fmain%2Fpyproject.toml&search=eavekit%3E%3D%28%5B0-9.%5D%2B%29&replace=%E2%89%A5%20$1&label=Framework&color=blue)](https://github.com/eavekit/eavekit/releases)
[![Python](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Feavekit%2Feavekit-plugin-collect%2Fmain%2Fpyproject.toml&label=Python)](https://www.python.org/downloads/)
[![License](https://img.shields.io/github/license/eavekit/eavekit-plugin-collect?label=License)](LICENSE)

Accept content that your app's users choose to send, with field checks, source verification, withdrawal and deletion on expiry.

## What it does

- Each app can have several forms, each with its own fields, limits and retention, without changing any code.
- Every field is checked. Files can't be uploaded, and there's no type of field that skips the checks. Long numbers such as student IDs and phone numbers, and web addresses, aren't accepted.
- Can collect the structure of a web page. Its text has to be replaced by numbered names first. The server checks again, and refuses the whole submission if it finds any text that wasn't replaced.
- Release builds include a separate key and sign what they send, so you can tell whether it came from your app. If one version's key leaks, you can disable just that version.
- Identical content is merged into one item, with only the number of people recorded. When you've dealt with it, click “Mark as done” and the content is deleted right away.
- Each sender gets a receipt, which they can use to withdraw what they sent or see what came of it.
- Available in Simplified Chinese and English.

It doesn't identify senders or record who they are. What's received is stored only as text and never run. The key in an app package can be extracted, so the signature stops only most unrelated submissions. The owner still has to look at the content and decide whether to use it.

## Install and turn on

Requires protocol 0.1 and framework 0.1.32. Supports SQLite, PostgreSQL, MySQL and MariaDB, and several processes. Creating the plugin takes no arguments.

```bash
pip install vendor/*.whl
```

```python
kit = Kit(Site(), [Collect()])
```

1. Have your gateway forward the public `/give/` to the plugin's `/collect/give/`. Allow only `/give/app/form` and the `/state` and `/withdraw` below it, and only GET and POST. Don't forward cookies, don't keep an access log, and limit the requests per second.
2. The gateway has to pass the visitor's address to the site. Otherwise the limit for a single network counts everyone together.
3. Fill in `collect_url`, for example `https://www.example.com/give`. Only then does the page show full addresses.
4. On the “Submissions” page, click “Add form”, check it, then click “Enable”. New forms are disabled by default.
5. To verify the source, click “Create master key” and add it to your build as described in [Verify the source](#verify-the-source).

The public addresses don't check which web page a request comes from, and don't return CORS headers. If web pages need to submit directly, allow it in your site's configuration.

On a site with Plugin Manager, install it from the admin panel and it's ready to use. To add the page yourself:

```js
import collect from 'eavekit-collect-web/page.js'
```

Put `collect(host)` in the `plugins` of `createKit`.

The plugin also provides a tab in `downloads.app` for the page that manages your apps:

- `component` takes the app's name in the `app` property and manages only that app.
- `apps()` returns the apps that have forms. It's empty until loaded, and the page updates on its own after that.
- `badge(app)` returns how many of that app's items haven't been dealt with.
- When `can()` is false, the tab isn't shown.

To stop using it, first disable each form on the page. Or remove the plugin from the list and restart, and the public addresses stop working too.

### Define a form

A form is a piece of JSON that you paste into the page. For a complete example, see [examples/school.json](examples/school.json).

```json
{
  "app": "my-app", "name": "feedback", "title": "User feedback", "label": "kind",
  "fields": [
    {"key": "kind", "name": "Type", "kind": "choice", "choices": ["Not working", "Feature request"], "same": true},
    {"key": "text", "name": "Details", "kind": "text", "most": 200, "same": true},
    {"key": "app", "name": "App", "kind": "build", "must": false}
  ],
  "limits": {"each": 200, "total": 2000, "days": 180}
}
```

- `label` is the field used as the name in the list. That field is required, has `same` set, and is of type `text`, `choice` or `host`.
- When all fields with `same` are equal, submissions are merged into one.
- A field is required unless `must` says otherwise.

| `kind` | What it accepts |
|---|---|
| `text` | One line of text, up to `most` characters and never more than 200. Five digits in a row, `@`, `<`, `>` and `://` aren't accepted |
| `choice` | One of `choices`. `said` can give each choice a name to show in the admin panel, such as `{"auto": "Detected automatically"}` |
| `number` | An integer from `least` to `most` |
| `host` | A protocol and domain, with an optional port and no path |
| `path` | The path of a web address, up to 200 characters, without parameters. Five digits in a row and segments of 40 characters or more aren't accepted |
| `clock` | A time, such as `08:00` |
| `build` | `{"version": "1.0.0", "platform": "windows"}`. If there's a signature, it has to match the one in the signature |
| `shape` | The structure of a web page with its text replaced, up to `most` characters. `names` are the names to number: with “Course”, “Course1” to “Course999” are accepted. `keep` lists words to leave as they are. `times` keeps weekdays, periods, week numbers and numbers of up to two digits |
| `group` | A group of fields, written in `fields` |
| `rows` | Several rows of the same structure, up to `most`. Each row's fields are written in `fields` |

`shape` accepts only tables and `div`, `span`, `p`, `br`, `hr`, `ul`, `li`, and only the attributes `id`, `class`, `rowspan`, `colspan`. It's written like a browser's `outerHTML`, and the only escapes accepted are `&nbsp;`, `&amp;`, `&lt;` and `&gt;`. The only symbols accepted are those listed in `SIGNS` in [shape.py](eavekit_collect/shape.py). Some characters look like Chinese characters or digits but count as symbols, so the sender has to replace text by that list too.

| `limits` | Default | Description |
|---|---|---|
| `bytes` | 65536 | The most bytes in each submission. It can't be raised |
| `each`, `total` | 200, 2000 | Submissions with a verified source accepted per day, from one network and in total. For IPv6, a /64 counts as one network |
| `loose_each`, `loose_total` | 10, 50 | The same for submissions without a verified source, counted separately |
| `waiting` | 2000 | Stops accepting when this many items haven't been dealt with, and starts again once you've dealt with some |
| `samples` | 3 | How many different versions to keep for each item at most |
| `days` | 180 | The longest time to keep something, in days from when it was sent. If several people send the same thing, the last one counts |

Submissions that were merged without storing anything new don't count towards these limits. They're counted separately, up to ten times as many.

### Connect your app

1. First `GET` the address, which returns `{"open": true, "version": 1, "max": 65536, "now": 1798261200}`. Only if it's open, ask the user whether they'd like to send something, and show them all of it before sending.
2. `POST` JSON to the same address. It returns `{"receipt": "…"}`. Keep the receipt only on the user's device.
3. `POST` `{"receipt": "…"}` to the address with `/state` at the end to get `new`, `done` (with the `note` the owner wrote) or `gone`.
4. `POST` to the address with `/withdraw` at the end to withdraw. It returns 204.

Receipts that were withdrawn, have expired or never existed all return `gone`, without saying which.

| Status | Meaning |
|---|---|
| 401 | The signature is wrong, expired or already used, or that version is disabled |
| 413 | The content is too large |
| 422 | A field doesn't meet the rules. `field` says which. Nothing was stored |
| 429 | Today's limit has been reached |
| 503 | No longer accepting submissions |

### Verify the source

The master key is 64 hex digits, turned back into 32 bytes before use. Keep it only in your build process, never in the repository or the app package. When you build, calculate these two and put them in the package:

```
version key = HMAC-SHA256(master key, "app/version/platform")
header name = "X-" + first 12 hex digits of HMAC-SHA256(master key, "app/header")
```

When you `POST`, send that header with `version/platform;seconds;nonce;signature`. Work out the seconds from `now`, within 10 minutes either way. The nonce is 32 lowercase hex digits and can't be used twice. The signature is the HMAC-SHA256 of the text below with that version's key (the 32 raw bytes), in lowercase hex:

```
"give1\n" + "app/form\n" + version/platform + "\n" + seconds + "\n" + nonce + "\n" + SHA-256 of the request body
```

You can check your result against the example in `test_signature_as_agreed` in [tests/test_collect.py](tests/test_collect.py). Submissions without this header are still accepted, and marked as not verified.

To change the master key, create the new one first. Both can be used at the same time. After you revoke the old key, versions built with it are marked as not verified too.

## Dependencies

No other plugin is required.

- Required: `vault`, to encrypt the master key and calculate the day's marks; and `step_up`, to verify identity again before changing a form, creating or revoking a key, or deleting a form.
- Optional: `people`, to tell everyone who can manage submissions when a master key is created.
- For other plugins: `monitor.checks` reports forms that are enabled but have stopped accepting, with the reason, and master keys that can't be decrypted.
- For other pages: `downloads.app` in the front end, see [Install and turn on](#install-and-turn-on).

## Settings

| Key | Name | Default | Description |
|---|---|---|---|
| `collect_url` | Public address | Empty | For example `https://www.example.com/give`. Used for the addresses shown on the page, and doesn't affect what's accepted |
| `collect_space` | Total storage limit | 512 | In MB, 1 to 10240. Counts only the content received, not receipts. New content is refused once the limit is reached |

## Permissions

| Key | What it allows | Suggested for |
|---|---|---|
| `collect:read` | View submissions | Administrators |
| `collect:manage` | Manage forms, submissions and keys | The owner |

## API

| Route | Who can call it | What it does |
|---|---|---|
| `GET /collect` | `collect:read` | Returns the forms, the number of items in each, and existing keys |
| `POST /collect/forms` | `collect:manage`, with identity verified again | Adds a form. If it exists, updates its fields and limits and leaves received content unchanged |
| `POST /collect/forms/{id}/switch` | `collect:manage` | Enables or disables it, as given by `open` |
| `POST /collect/forms/{id}/remove` | `collect:manage`, with identity verified again | Deletes the form and everything it received |
| `GET /collect/forms/{id}/items` | `collect:read` | Lists what was received, items not dealt with first, 50 at a time. `after` is how many to skip |
| `GET /collect/items/{id}` | `collect:read` | Returns the content kept for one item |
| `POST /collect/items/{id}/done` | `collect:manage` | Marks it as done and deletes the content right away. `note` says which version deals with it |
| `POST /collect/items/{id}/remove` | `collect:manage` | Deletes the whole item |
| `POST /collect/keys` | `collect:manage`, with identity verified again | Creates a master key for an app. The full key is returned only once. Two at most |
| `POST /collect/keys/{id}/remove` | `collect:manage`, with identity verified again | Revokes a master key |
| `POST /collect/stops` | `collect:manage` | Disables or restores a version |
| `GET /collect/give/{app}/{name}` | Public | Says whether submissions are being accepted |
| `POST /collect/give/{app}/{name}` | Public | Sends one submission and returns a receipt |
| `POST /collect/give/{app}/{name}/state` | Public, with a receipt | Says what came of it |
| `POST /collect/give/{app}/{name}/withdraw` | Public, with a receipt | Withdraws it |

## Tables

| Table | What it stores | Personal data |
|---|---|---|
| `collect_form` | Each form's fields and limits | No |
| `collect_key` | Encrypted master keys | No |
| `collect_stop` | Disabled versions | No |
| `collect_item` | Each item's name, whether its source was verified, and the version that deals with it | Depends on what you collect |
| `collect_body` | The content received | Depends on what you collect. Doesn't say who sent it |
| `collect_receipt` | Hashes of receipts | No |
| `collect_seen` | How many submissions one network sent that day. Addresses are kept only as keyed digests and deleted the next day | A digest can't identify a person |
| `collect_once` | Nonces already used, deleted after half an hour | No |

The last five tables aren't backed up. Their comment is `不进备份` (“not backed up”), and the Backup plugin skips them. On PostgreSQL this needs Backup 0.2.12 or later, and Alerts tells you to update if it's older. If you back up PostgreSQL another way, skip them with `pg_dump --exclude-table-data='collect_(item|body|receipt|seen|once)'`. They can't be skipped when you copy the whole data directory, in archived logs (WAL) or on replicas. Backing up SQLite copies the whole file, so they can't be skipped there either.

Content that was accepted is still there after the database crashes, for example in a power cut. `collect_seen` and `collect_once` hold data only briefly. On PostgreSQL they're unlogged tables and are emptied by a crash: the day's counts start again, and content already received isn't affected.

## Disable and remove

The tables are kept after you disable the plugin, the public addresses stop working, and expired content is no longer deleted automatically. So if you no longer need it, delete each form on the page first, then remove the plugin, and finally drop these eight tables.

## Upgrade notes

For what changed in each version, how to upgrade and whether you can roll back, see [CHANGELOG.md](CHANGELOG.md) (Chinese).

## Development

```bash
pip install vendor/*.whl
pip install --find-links vendor -e '.[dev]'
pytest && (cd web && node --test)
```

Testing on PostgreSQL, MySQL or MariaDB wipes the target database, so point it only at an empty one kept for testing:

```bash
EAVEKIT_TEST_DB=postgresql+psycopg://user:password@127.0.0.1/empty pytest
```

[Testing](https://github.com/eavekit/eavekit/blob/main/docs/en/test-a-plugin.md) · [Releasing](https://github.com/eavekit/eavekit/blob/main/docs/release.md) (Chinese)

## License

[Apache-2.0](LICENSE)
