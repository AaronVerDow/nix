{
  fetchFromGitHub,
  python3Packages,
}:

python3Packages.grip.overridePythonAttrs (old: {
  pname = "grip-master";
  version = "4.6.2-unstable-2023-10-13";

  src = fetchFromGitHub {
    owner = "joeyespo";
    repo = "grip";
    rev = "a3f0ab5c8942ac15cf68f790b80c0a43b3a4c71e";
    hash = "sha256-ZOkuzGXgNJw9tj7/MATBojEmDszK7FcYyYKy59Qo19I=";
  };

  patches = [ ];
  doCheck = false;

  meta = old.meta // {
    description = "Preview GitHub Markdown files locally, built from upstream master";
  };
})
