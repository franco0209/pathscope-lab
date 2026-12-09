# web

The browser front end lives in `web/` (React, TypeScript, Vite). See `web/README.md` for how to
build and develop it. Summary:

```bash
cd web && npm ci && npm run build && cd ..
pathscope serve --root my-campaigns     # open the printed address
```

It uses only the [API](api.md). Nothing leaves the machine unless you switch on the OpenStreetMap
basemap, which requests map tiles for the area of the campaign.
