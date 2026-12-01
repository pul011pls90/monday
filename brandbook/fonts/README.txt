MONDAY Brand Book — font mounting
=================================

Drop the licensed Raptor V3 Extra Bold file here with one of these exact names:

  RaptorV3-ExtraBold.woff2   (preferred)
  RaptorV3-ExtraBold.otf

styles.css already declares the @font-face ("Raptor V3", weight 800) and also
tries a locally installed "Raptor V3 Extra Bold". No other change is needed.

Until the file is mounted the display stack falls back to:
  Plus Jakarta Sans 800 -> Syne 800 -> Inter 800 -> system sans-serif
(Cyrillic glyphs for ОРТ / ЕГЭ fall through to Inter 800.)

The "Typography" chapter shows a live status pill: green when Raptor V3 is loaded,
grey when a fallback is active.
