# Firebase (not used by the phone app yet)

The phone app talks only to a PHANTOM gateway, so it does not need Firebase today. If a phone with
data should later call Firebase AI Logic itself, initialise it in code (no google-services.json needed):

- Project ID: phantom-251cd
- Android App ID: 1:418469259473:android:18f1e41b9766258d15fdf0
- API key: the project's web API key (see phantom_node/static/firebase-config.js)
