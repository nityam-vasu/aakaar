# Changed by the Aakaar developers, 2026
moduledir = join_paths(modulesdir, 'aakaar_catalog_gen')

conf = configuration_data()
conf.set('VERSION', app_version)
conf.set('PYTHON', python_bin.full_path())
conf.set('localedir', localedir)
conf.set('pkgdatadir', pkgdatadir)
conf.set('privateaakaar_catalog_gendir', privateaakaar_catalog_gendir)

configure_file(
  input: 'aakaar-catalog-gen.in',
  output: 'aakaar-catalog-gen',
  configuration: conf,
  install: true,
  install_dir: get_option('bindir')
)

install_data([
    '__init__.py',
    'aakaar_catalog_db.py',
    'aakaar_gir_data.py',
    ],
    install_dir: moduledir)


sources = [
  'aakaar_catalog_utils.c',
]

headers = [
  'aakaar_catalog_utils.h',
]

gtk_libraries = [['4', gtk4_dep]]

if gtk3_dep.found()
gtk_libraries += [['3', gtk3_dep]]
endif

# Build private library against Gtk 3 and 4
foreach d : gtk_libraries
  ver = d[0]
  dep = d[1]
  libaakaarcatalogutils = shared_library('aakaarcatalogutils-@0@'.format(ver),
    sources,
    dependencies: dep,
    install: true,
    install_dir: privateaakaar_catalog_gendir,
  )

  gnome.generate_gir(
    libaakaarcatalogutils,
    sources: sources + headers,
    includes: 'Gtk-@0@.0'.format(ver),
    nsversion: '@0@.0'.format(ver),
    namespace: 'AakaarCatalogUtils',
    identifier_prefix: 'AakaarCatalogUtils',
    symbol_prefix: 'aakaar_catalog_utils',
    header: 'aakaar_catalog_utils.h',
    install: true,
    install_dir_typelib: privateaakaar_catalog_gendir,
  )
endforeach
