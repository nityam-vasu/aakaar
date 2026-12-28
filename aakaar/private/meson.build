# Changed by the Aakaar developers, 2026

sources = [
  'aakaar_private.c',
]

headers = [
  'aakaar_private.h',
]

cc = meson.get_compiler('c')
m_dep = cc.find_library('m')
gtk4_wayland_dep = dependency('gtk4-wayland')

# Build private library against Gtk 3 and 4
private_libs = [['4', [gtk4_dep, m_dep, gtk4_wayland_dep]]]
if gtk3_dep.found()
  private_libs += [['3', [gtk3_dep, m_dep]]]
endif

foreach d : private_libs
  ver = d[0]
  dep = d[1]
  libaakaarprivate = shared_library('aakaarprivate-@0@'.format(ver),
    sources,
    dependencies: dep,
    install: true,
    install_dir: privateaakaardir,
    override_options: [
        'werror=false',
    ],
  )

  gnome.generate_gir(
    libaakaarprivate,
    sources: sources + headers,
    includes: 'Gtk-@0@.0'.format(ver),
    nsversion: '@0@.0'.format(ver),
    namespace: 'AakaarPrivate',
    identifier_prefix: 'AakaarPrivate',
    symbol_prefix: 'aakaar_private',
    header: 'aakaar_private.h',
    install: true,
    install_dir_typelib: privateaakaardir,
  )
endforeach
