Scripts that wrote the curated JSON one level up. Each takes the output
directory: `python3 g_words.py ..`. The JSON files are the source of truth
the pipeline reads; rerun a script only to regenerate its file, then run
`python3 ../check.py`.
