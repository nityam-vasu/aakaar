# Changed by the Aakaar developers, 2026
application_id = 'io.github.nityam_vasu.Aakaar'

# Scalable app icon
scalable_dir = 'hicolor' / 'scalable' / 'apps'
install_data(
  scalable_dir / ('@0@.svg').format(application_id),
  install_dir: get_option('datadir') / 'icons' / scalable_dir
)

# MIME (project file) icon
mimetypes_dir = 'hicolor' / 'scalable' / 'mimetypes'
install_data(
  mimetypes_dir / ('@0@.mime.svg').format(application_id),
  install_dir: get_option('datadir') / 'icons' / mimetypes_dir
)

# Symbolic icon (recolored by GTK)
symbolic_dir = 'hicolor' / 'symbolic' / 'apps'
install_data(
  symbolic_dir / ('@0@-symbolic.svg').format(application_id),
  install_dir: get_option('datadir') / 'icons' / symbolic_dir
)

# Raster sizes, for desktops that do not scale SVG icons.
icon_sizes = ['16', '24', '32', '48', '64', '128', '256', '512']
foreach size : icon_sizes
  sizedir = 'hicolor' / (size + 'x' + size)
  install_data(
    sizedir / 'apps' / ('@0@.png').format(application_id),
    install_dir: get_option('datadir') / 'icons' / sizedir / 'apps'
  )
  install_data(
    sizedir / 'mimetypes' / ('@0@.mime.png').format(application_id),
    install_dir: get_option('datadir') / 'icons' / sizedir / 'mimetypes'
  )
endforeach
