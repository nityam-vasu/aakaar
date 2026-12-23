
sources = [
  'cmb_private.c',
]

headers = [
  'cmb_private.h',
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
  libcmbprivate = shared_library('cambalacheprivate-@0@'.format(ver),
    sources,
    dependencies: dep,
    install: true,
    install_dir: privatecambalachedir,
    override_options: [
        'werror=false',
    ],
  )

  gnome.generate_gir(
    libcmbprivate,
    sources: sources + headers,
    includes: 'Gtk-@0@.0'.format(ver),
    nsversion: '@0@.0'.format(ver),
    namespace: 'CambalachePrivate',
    identifier_prefix: 'CmbPrivate',
    symbol_prefix: 'cmb_private',
    header: 'cmb_private.h',
    install: true,
    install_dir_typelib: privatecambalachedir,
  )
endforeach
