# Contributing

Thank you for helping! Issues and pull requests are welcome in English, French or Arabic.

## Report a problem

Open an issue with what you did, what you expected and what happened. Remove passwords, tokens and private paths from logs first. For a security problem, follow [SECURITY.md](SECURITY.md) instead.

## Improve a translation

Translations live in [`tableau/langues/en.json`](tableau/langues/en.json) and [`ar.json`](tableau/langues/ar.json). The key is the French sentence, the value its translation. No programming needed: edit the value, right on GitHub if you like. A review of the Arabic by native speakers is especially welcome.

- `{}` is a value: keep it. Use `{0}`, `{1}` to change the order.
- `{0|# task;# tasks}` is a plural. English has two forms; Arabic has four: one, two, 3–10, 11 and more.
- In `[étape|step]`, translate only the part after the bar.

To add a language, copy a catalogue, then look for `'ar'` in `tableau/i18n.js`, `tableau/serveur.py` and `saqrflow/langue.py`.

## Change the code

```sh
python3 -m saqrflow     # start it; SAQRFLOW_DONNEES=/tmp/try uses a separate data folder
scripts/check.sh        # every check that GitHub runs
```

- The code and its comments are in French, for historical reasons. English comments in new code are fine; the interface text stays in French in the source, with its two translations in the catalogues.
- No dependency and no build step: Python's standard library and plain JavaScript.
- Every page must work on a phone, from the keyboard, and right to left.
- Add a test with a fix.

By contributing, you agree that your work is published under [AGPL-3.0](LICENSE).
