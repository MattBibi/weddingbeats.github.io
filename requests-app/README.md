# Wedding Beats song requests

The marketing site links to `/requests/`. The request service, its web client, tests and deployment templates are maintained together as a private AWS release. The static site has no role in verifying access or sending email.

For the private source, locate the `weddingbeats-private-releases` stack in ca-central-1 and use its BucketName output. The matching source archive for this revision is `wedding-requests/releases/b67097a740d8d2d9/source.zip`. Its SHA-256 is `835de7cd7888ece3063e8cd9750836b413eba3a0c05549e4d2265bea0446e2fe`.

Extract the source into a private working directory outside this Pages repository, follow the enclosed README and run `python3 package.py`. Keep server settings, uploaded archives and the offline demo out of GitHub Pages. Apply the tag `Project=weddingbeats.ca` to the deployment stack and any associated resources.

Verify the app, guest links and email delivery before publishing the marketing links. The sample PDF in `assets/` only contains illustrative requests.
