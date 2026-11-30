{
  config,
  lib,
  pkgs,
  ...
}: let
  cfg = config.services.huggingface-models;

  modelType = lib.types.submodule {
    options = {
      repo = lib.mkOption {
        type = lib.types.str;
        description = "Hugging Face repository that contains the model file.";
        example = "unsloth/Qwen3.8-27B-GGUF";
      };

      file = lib.mkOption {
        type = lib.types.str;
        description = "Path of the model file within the repository.";
        example = "Qwen3.8-27B-UD-Q4_K_XL.gguf";
      };

      files = lib.mkOption {
        type = lib.types.listOf lib.types.str;
        default = [];
        description = ''
          Additional file patterns to download. The primary {option}`file` is
          always downloaded. Patterns may contain globs, which is useful for
          split models.
        '';
        example = ["Qwen3.5-122B-A10B-Q4_K_S-0000*-of-00003.gguf"];
      };

      revision = lib.mkOption {
        type = lib.types.str;
        default = "main";
        description = "Repository revision to download the file from.";
      };
    };
  };

  downloadIncludes = model:
    lib.concatMapStringsSep " " (
      file: "--include ${lib.escapeShellArg file}"
    ) ([model.file] ++ model.files);

  downloadModels = pkgs.writeShellApplication {
    name = "huggingface-models-download";
    runtimeInputs = [pkgs.python3Packages.huggingface-hub];
    text = ''
      mkdir -p "${cfg.directory}"

      ${lib.concatStringsSep "\n" (lib.mapAttrsToList (_: model: ''
          if [[ -f "${cfg.directory}/${model.file}" ]]; then
            echo "${model.file} already exists, skipping download"
          else
            echo "Downloading ${model.file} from ${model.repo}"
            hf download "${model.repo}" \
              --revision "${model.revision}" \
              ${downloadIncludes model} \
              --local-dir "${cfg.directory}"
          fi
        '')
        cfg.models)}
    '';
  };
in {
  options.services.huggingface-models = {
    enable = lib.mkEnableOption "automatic Hugging Face model downloads";

    directory = lib.mkOption {
      type = lib.types.str;
      default = "/var/lib/huggingface-models";
      description = "Directory where the model files are downloaded.";
    };

    user = lib.mkOption {
      type = lib.types.str;
      default = "root";
      description = "User that owns and downloads the model files.";
    };

    group = lib.mkOption {
      type = lib.types.str;
      default = "root";
      description = "Group that owns the model files.";
    };

    models = lib.mkOption {
      type = lib.types.attrsOf modelType;
      default = {};
      description = ''
        Hugging Face model files to download. The attribute name identifies the
        model and is also used as the key in {option}`modelPaths`.
      '';
      example = lib.literalExpression ''
        {
          qwen = {
            repo = "unsloth/Qwen3.8-27B-GGUF";
            file = "Qwen3.8-27B-UD-Q4_K_XL.gguf";
          };
        }
      '';
    };

    modelPaths = lib.mkOption {
      type = lib.types.attrsOf lib.types.str;
      readOnly = true;
      description = ''
        Paths of the downloaded model files, keyed by the names from
        {option}`models`.
      '';
    };
  };

  config = lib.mkMerge [
    {
      services.huggingface-models.modelPaths =
        lib.mapAttrs (
          _: model: "${cfg.directory}/${model.file}"
        )
        cfg.models;
    }

    (lib.mkIf cfg.enable {
      systemd.services.huggingface-models = {
        description = "Download Hugging Face model files";
        wantedBy = ["multi-user.target"];
        after = ["network-online.target"];
        wants = ["network-online.target"];

        serviceConfig = {
          Type = "oneshot";
          RemainAfterExit = true;
          User = cfg.user;
          Group = cfg.group;
          ExecStart = lib.getExe downloadModels;
        };
      };
    })
  ];
}
