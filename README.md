# Sanction Processing for CACE 2027

This project contains a Python script usable to manage sanctions
processing for registrants for CACE 2027 and should be easily
updatable to manage this for other users besides the one it is
designed for and for subsequent years of CACE or for other
conferences.

## Instructions for use

From a shell in this repository, install the Python dependency and run:

```sh
python -m pip install -r requirements.txt
python sanctions.py --config config.example.json
```

For a reusable, private config tailored to your paths, run the interactive
setup once:

```sh
python sanctions.py --init-config ~/.config/cace-sanctions.json
python sanctions.py --config ~/.config/cace-sanctions.json
```

The setup prompts for the registration mechanism, sanctions directory,
optional alternate search directories, optional fixed input file and log path.
Generated configs are restricted to the current user where supported. The
conference ID is never written to a config: set the environment variable named
by `conference_id_env` through an approved secret manager or secure environment
configuration. Command-line options override values from `--config`.
The optional `yes` setting skips source-file and cutoff confirmations only.
The final upload-success question always requires an explicit response so the
log cannot be marked uploaded automatically.

The script:

1. Finds the newest matching registrant export in the sanctions directory
   configured by `--output-dir`, plus any alternate directories supplied with
   repeatable `--alternate-dir` options. No alternate directories are checked
   unless they are specified.
2. Shares the filename date/ID and modification time, then asks for
   confirmation.
3. Reads the log and asks for confirmation of the latest uploaded
   registrant cutoff.
4. Uses the selected registration mechanism to read the export, removes
   registrants at or before the cutoff, rejects semicolons and missing required
   attendee values, and writes a dated upload file.
5. Adds a `PENDING` log entry, asks whether the manual upload succeeded, and
   changes the entry to `UPLOADED` or removes it.

If the log is missing, empty, or contains no `UPLOADED` entry, no cutoff is
applied and all valid registrants in the selected export are included. Review
the upload file before submitting it.

Use `python sanctions.py --help` for explicit input, output, and log paths.
The script never performs the ACM upload.

`config.example.json` shows the CACE 2027 mechanism and local path defaults.
Copy it before editing; do not commit personal configs or place secrets in
them. Config paths that are relative are resolved relative to the config file.

## Specializing for use for other users or conferences

The required `--registration-mechanism` option selects how source files are
discovered and parsed. The current mechanism is `cs-can-xlsx`, for CS-CAN
full-export workbooks.

All run settings can also be stored in JSON: `registration_mechanism`, `input`,
`output_dir`, `alternate_dirs`, `log`, `yes`, and `conference_id_env`. Omit or
set `input` and `log` to `null` to use automatic input discovery and the
default log path. `alternate_dirs` may be an empty list.

To add another registration system:

1. Add `registration_mechanisms/<name>.py` with `MECHANISM_NAME`,
   `FILENAME_PATTERN`, and `extract_registrants(path)`.
2. Make the extractor return records as `(last_name, first_name, email,
   registration_datetime)` tuples. Dates must be `datetime` values; the shared
   pipeline handles semicolon validation, cutoff filtering, and output.
3. Register the mechanism in `registration_mechanisms/__init__.py`.
4. Run it with `python sanctions.py --registration-mechanism <name>`.

The filename pattern must include a capture group for the file's date or ID,
used in the human-readable log. Explicit `--input` files must also match the
selected mechanism's filename pattern.

Set `CACE_CONFERENCE_ID` in the user's environment using an approved secret
manager or other secure storage; do not put it in this repository or pass it
as a command-line argument. If `conference_id_env` is changed in a config,
set the conference ID in that named environment variable. Collaborators
processing the same conference must receive the ID through an approved secure
channel. For another conference, add a mechanism for its source format and
update conference-level defaults as needed.

For a conference ID considered low sensitivity, one option is a local,
Git-ignored shell script:

1. Confirm `.secrets/` is ignored with `git check-ignore -v .secrets/env.sh`
   and that the file is not already tracked. Git ignore does not protect
   files already tracked.
2. Create `.secrets/env.sh` with a text editor, containing
   `export CACE_CONFERENCE_ID='your-conference-id'`, replacing the placeholder
   with the ID. Use the configured variable name if it differs.
3. Restrict access with `chmod 700 .secrets` and
   `chmod 600 .secrets/env.sh`. Before running the program, load it in the
   current shell with `source .secrets/env.sh`; afterwards, use
   `unset CACE_CONFERENCE_ID` if desired.

Only source a script you trust: sourcing executes its contents. Git ignore does
not encrypt the file or protect it from backups or other local access. Use an
approved secret manager instead when stronger protection is needed, and share
the ID with collaborators through an approved secure channel.

## Design Notes

### Automatable

The conference ID and uploader password are secrets. The script reads the
conference ID from `CACE_CONFERENCE_ID`; obtain it and the upload password
from an authorized secret manager or conference chair. Never store either
secret in this repository.

Our conference registration manager (CS-CAN, for us) sends us a record in `.xlsx` format with the following information:

+ A bunch of ticket info
+ *Attendee First Name*
+ *Attendee Last Name*
+ *Attendee Email*
+ A bunch more ticket info and attendee details
+ *Order Date*
+ A bunch of order details

The file may have multiple tabs. We expect that every tab would
contain registrants we may need to check. The column order and
identity may differ somewhat between tabs, but the key columns should
be there, with the same headers.

Other conference registration systems may use a different record format. Add
a separate mechanism module and register it as described above rather than
changing the existing CS-CAN parser.

The required data consists of the highlighted fields and the conference ID
supplied through `CACE_CONFERENCE_ID`.

We then want to generate one row per registrant since the last batch
of registrations were checked in a dated `.txt` file. Each row is semicolon separated with the
fields:

+ Last (Family) Name
+ First (Given) Name
+ Email
+ Event ID
+ Registration Date

No header row should be included.

The Registration Date should be in the format `DD-MON-YYYY HH24:MI:SS
EDT/EST` and in the Eastern Daylight Time or Eastern Standard Time as
New York City time dictates.

Double-quotes may not be used; so, in the unlikely event that one of
these fields contains a semicolon, that should cause a visible error
rather than proceeding silently.

We should have a log file and, each time we upload, we should log the
last uploaded registrant as a new entry in the file. On subsequent
uploads, we access that log file and exclude registrants from at or
before that time from the next upload.

(Actually performing the upload will be a manual step. The person
responsible needs to “roll back” the log file if they do not perform
that upload for some reason.)

By default, files are stored in `/mnt/c/Users/wolf/OneDrive - UBC/Documents/committees/cace/2027/sanctions`.
This default is configurable with `--output-dir`:

+ Upload formatted files (should be named to include the date/time of the last uploaded registrant so that they naturally sort into recency order)
+ A single log file named `cace-2027-registrant-sanctions-check.log`
+ Downloaded registrant files in the format `CACE-2027-registrants-<DATE OR OTHER ID>-full-export.xlsx`, where `<DATE OR OTHER ID>` is a placeholder rather than literal text. Add optional search locations with repeatable `--alternate-dir` options; for example, use `--alternate-dir /mnt/c/Users/wolf/Downloads` if downloads are commonly kept there.

The conference ID and uploader password were committed to repository history.
Local history has been rewritten to remove them. To remove them from the hosted
repository, a maintainer must force-push the rewritten branches and tags
(coordinate with collaborators first, since their clones will need to be
synchronized or re-cloned). Revoke and replace the exposed secrets.

Overall, then, when run the script should:

+ Locate the downloaded registrant file to use (the most recent in either of the two locations indicated above).
+ Double-check with the user that the file found is the one to open and use by sharing the `<DATE OR OTHER ID>` part of the filename along with the file’s creation date.
+ Determine the latest registrant upload date/time based on the log file and get confirmation from the user to proceed with updates since that date/time.
+ Process the registrant file, removing all rows with a registration date at or before the provided one and retaining all newer rows.
+ Produce the new upload formatted file, naming it appropriately.
+ Update the log.
+ Inform the user what has been done, including how many records were in the registrant file, how many were recent enough to include in the upload file, that the log has been updated and with what date/time, and ending with an easy-to-copy path to the upload file to use and instructions from the “To Be Completed Manually” section below about what to do next.
+ Pause and await confirmation from the user that they uploaded. If they indicate that they could not upload, inform them that the log line has been deleted and the user can try the same action again if desired.

A pair of sample files is available in the `sample` folder. It uses an invented
Event ID. The workbook contains an older registration and two newer
registrations. If the uploaded cutoff is `14-DEC-2026 21:16:39 EST`, the older
row is excluded and the two newer rows are included. If the cutoff is later
than all three rows, the script produces no upload file.

### To Be Completed Manually

Upload the file to https://files.acm.org/u/conference-registration-files.

This requires the uploader’s name, company name, and email. Obtain the
password from the conference chair or authorized secret manager; do not record
it in the repository.

Silence indicates success. If there is a problem, the General Chairs should receive an e-mail follow up from ACM.

If you’re unable to upload, it is critical to update the log file above to exclude the last line.
