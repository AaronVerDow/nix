{
  python3,
  writeShellScriptBin,
}:
writeShellScriptBin "wine-font-cleanup" ''
  exec ${python3}/bin/python3 ${./wine-font-cleanup.py} "$@"
''
