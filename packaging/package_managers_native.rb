# Run with brew ruby. Only the trusted generator's reconstructed text reaches stdin.
require "cask/cask_loader"
require "simulate_system"
require "json"

source = STDIN.read
results = {}
{ "arm64" => :arm, "x86_64" => :intel }.each do |name, arch|
  Homebrew::SimulateSystem.with(os: :macos, arch: arch) do
    cask = Cask::CaskLoader.from_content(source)
    apps = cask.artifacts.grep(Cask::Artifact::App).map { |app| app.source.basename.to_s }
    results[name] = [cask.token, cask.version.to_s, cask.url.to_s, cask.sha256.to_s, apps]
  end
end
puts JSON.generate(results)
