# Run with brew ruby. Only the trusted generator's reconstructed text reaches stdin.
require "cask/cask_loader"
require "simulate_system"
require "json"
require "tmpdir"

results = {}
Dir.mktmpdir("pwb-cask-") do |dir|
  # Exercise the file loader's token/filename checks without opening a downloaded Ruby file.
  path = Pathname(dir)/"Casks"/"proxy-workbench.rb"
  path.dirname.mkpath
  path.binwrite(STDIN.read)

  { "arm64" => :arm, "x86_64" => :intel }.each do |name, arch|
    Homebrew::SimulateSystem.with(os: :macos, arch: arch) do
      cask = Cask::CaskLoader.from_path(path)
      app = cask.artifacts.first
      unless cask.artifacts.size == 1 && app.is_a?(Cask::Artifact::App) &&
             app.source == cask.staged_path/app.source.basename &&
             app.target == cask.config.appdir/app.source.basename
        abort "Expected one app at the image root, installed under its original name"
      end
      results[name] = [cask.token, cask.version.to_s, cask.url.to_s, cask.sha256.to_s, [app.source.basename.to_s]]
    end
  end
end
puts JSON.generate(results)
