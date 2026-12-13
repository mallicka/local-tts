# Release evidence record

Copy to a private release tracker. Keep secrets, customer data and reviewer passwords out of this form.

| Field | Value |
| --- | --- |
| Product version, commit and tag | |
| Channel, OS build, architecture and device | |
| Bundle ID or package identity and build number | |
| Toolchain versions and CI run URL | |
| Artifact filename, size and SHA-256 | |
| Signing authority, certificate expiry and timestamp result | |
| Notary submission ID and staple result, if applicable | |
| Store product ID, submission ID and approved markets | |
| Runtime versions, model revisions and rights evidence | |
| Privacy page, support page and reporting route | |
| Fresh install, upgrade, uninstall and recovery results | |
| Known limitations and accepted exceptions | |
| Release owner, approver and release time | |
| Rollback owner and replacement plan | |

## Final decision

- [ ] The exact build passed the [test matrix](../testing-and-release.md).
- [ ] All shipping models and dependencies have documented rights.
- [ ] Signing, packaging and release assets match this channel.
- [ ] Reviewer instructions were tested from a new account.
- [ ] No credentials, user data or unapproved binaries are included.
- [ ] A human owner approved publication.
- [ ] The downloaded or Store-installed product was retested after release.
