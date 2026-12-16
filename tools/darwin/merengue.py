# Make sure merengue always use wayland with cairo since there is no working DRI and libgl is Mesa softpipe

os.environ['GDK_BACKEND'] = 'wayland'
os.environ['GSK_RENDERER'] = 'cairo'

# Add merengue python module directory
sys.path.insert(1, os.path.join(bundle_lib, 'python3.14', 'site-packages', 'cambalache', 'priv'))
    
if __name__ == '__main__':
    import gi
    import signal
    
    from gi.repository import GLib
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    if len(sys.argv) != 3:
        print(f"Usage: merengue gtkversion command_socket", file=sys.stderr)
        exit()

    version = sys.argv[1]
    command_socket = sys.argv[2]

    gi.require_version("Gdk", version)
    gi.require_version("Gtk", version)

    from merengue import MrgApplication
    app = MrgApplication(command_socket=int(command_socket))
    app.run([])
