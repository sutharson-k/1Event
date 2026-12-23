# Sample content (Development only)
12 made-up events with drawn posters and photos. Titles end in "(Sample)" and every picture says so. Never load this into Production.

- `events.json`: the events. `make_images.py OUTPUT_FOLDER`: draws the pictures (Windows, uses the Bahnschrift font).
- Loaded on 23 December 2026. Rows in `Events` have `created_by` = `sample`, rows in `EventMedia` have `uploaded_by` = `sample`, and files are under `sample/` in the media bucket.
- To remove it, delete the `SlideshowItems` and `EventMedia` rows for those events, then the events, then the `sample/` files. Remove any registrations for them first.
