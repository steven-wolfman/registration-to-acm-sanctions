# Sanction Processing for CACE 2027

This project contains a Python script usable to manage sanctions
processing for registrants for CACE 2027 and should be easily
updatable to manage this for other users besides the one it is
designed for and for subsequent years of CACE or for other
conferences.

## Instructions for use

TODO

## Specializing for use for other users or conferences

TODO

## Design Notes

### Automatable

Note: this section should be edited to reflect the conference/user
specialization notes above. The password and conference ID should be
considered secrets and be stored appropriately so they do not enter
the repository, and the notes above on specialization should note that
collaborating with others on the same conference requires sharing that
secret. This note can be removed once all the updates it describes
have been made. Note that the manual steps section below also contains
secret data that needs to be hidden.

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

NOTE (removable once acted on): Other conference registration systems may use a different record format. Specializing to their format will require updating the script. The section for extracting those fields should be modularized in such a way that it is easy to update to use a different version in some central configuration file. That should be documented in the specialization area above and to the extent needed here. Then, this note can be removed.

The *highlighted* fields above are the four fields we need along with
our conference ID `[REMOVED]`.

We then want to generate one row per registrant since the last batch
of registrations were checked in a text file named with the conference
ID plus a `.txt` extension. Each row is semicolon separated with the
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

Files will mostly be stored in `/mnt/c/Users/wolf/OneDrive - UBC/Documents/committees/cace/2027/sanctions`:

+ Upload formatted files (should be named to include the date/time of the last uploaded registrant so that they naturally sort into recency order)
+ A single log file named `cace-2027-registrant-sanctions-check.log`
+ Downloaded registrant files in the format `CACE-2027-registrants-<DATE OR OTHER ID>-full-export.xlsx`, where `<DATE OR OTHER ID>` is a placeholder rather than literal text. These may also be in `/mnt/c/Users/wolf/Downloads`. 

Overall, then, when run the script should:

+ Locate the downloaded registrant file to use (the most recent in either of the two locations indicated above).
+ Double-check with the user that the file found is the one to open and use by sharing the `<DATE OR OTHER ID>` part of the filename along with the file’s creation date.
+ Determine the latest registrant upload date/time based on the log file and get confirmation from the user to proceed with updates since that date/time.
+ Process the registrant file, removing all rows with a registration date at or before the provided one and retaining all newer rows.
+ Produce the new upload formatted file, naming it appropriately.
+ Update the log.
+ Inform the user what has been done, including how many records were in the registrant file, how many were recent enough to include in the upload file, that the log has been updated and with what date/time, and ending with an easy-to-copy path to the upload file to use and instructions from the “To Be Completed Manually” section below about what to do next.
+ Pause and await confirmation from the user that they uploaded. If they indicate that they could not upload, inform them that the log line has been deleted and the user can try the same action again if desired.

A small pair of sample files is available in the `sample` folder. They use an invented Event ID.

NOTE: Improve the sample files by adding some extra rows and perhaps
excluding some in the output and documenting here that they would be
excluded if the last line of the log indicated some particular cutoff
date. I.e., a simple example file with vaguely plausible data. Update
the description in the previous paragraph to reflect the
changes. Then, remove this note.

### To Be Completed Manually

Upload the file to https://files.acm.org/u/conference-registration-files.

This requires the uploader’s name, company name, email, and the password: `[REMOVED - retrieve from secret manager]`

Silence indicates success. If there is a problem, the General Chairs should receive an e-mail follow up from ACM.

If you’re unable to upload, it is critical to update the log file above to exclude the last line.
# registration-to-acm-sanctions
