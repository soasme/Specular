# Specular

Specular uses AI agents and TLA+ to find bugs in systems code.

Use Linux, macOS, or WSL2. Install Python 3.10 or later, Bash, Git, JDK 21, Maven, and a
[supported agent CLI](https://github.com/specular-org/Specular/tree/main/docs/agents).
Sign in to the agent.

In a virtual environment, run:

```sh
python -m pip install specular-cli
specular --version
specular setup
specular run --artifact=/absolute/path/to/project my-project
```

The package name is **specular-cli**. The PyPI project named **specular** is unrelated.
Setup downloads tools, builds the analyzer, and asks before it configures an agent.
Specular stores runs and tools in `~/.specular`. After an upgrade, run `specular setup` again.

Use a trusted project. Agents can execute commands and send code to their provider.
An agent run can incur charges.

See the [usage guide](https://github.com/specular-org/Specular/blob/main/docs/Usage.md)
for options, CI, and examples.
