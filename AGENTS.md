# Image generation behavior

- When the user asks to generate, draw, or create an image, call the `generate_image` MCP tool in this repository instead of replying with only a prompt or describing how to generate it.
- Turn the user's request into a concise visual prompt. Use reasonable defaults for unspecified options and do not ask a follow-up unless an essential detail is missing.
- Default to model `gpt-image-2.6`, fast standard `flare`, 4K resolution, maximum quality, and high complexity. If the user explicitly emphasizes richer detail or highest fidelity, use `sunburst` while keeping 4K and maximum quality unless the user requests otherwise.
- After the tool succeeds, show or refer to the returned image. If the tool is unavailable or fails, explain the concrete issue without claiming an image was generated.
- This MCP currently supports text-to-image only. Do not claim it can edit or transform uploaded images.
