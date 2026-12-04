# Current library and service documentation

Use this procedure before settling an integration or building custom behavior a library, framework, or service may already provide. Repeat it if implementation exposes a new API question. Record the capability found, documentation source, applicable version, and any remaining uncertainty in the approach record.

1. Search Context7 for the library or service and the specific capability. Root and workers can use `curl`; an inspection agent with shell access disabled can fetch the same URL with a read-only web tool:

   ```bash
   curl -s "https://context7.com/api/v2/libs/search?libraryName=LIBRARY_NAME&query=TOPIC" | jq '.results[:5]'
   ```

2. Select the result that matches the actual provider and library. Do not assume the first hit is authoritative. Check the source and version against the dependency or service in use.
3. Fetch focused documentation with its returned library ID:

   ```bash
   curl -s "https://context7.com/api/v2/context?libraryId=LIBRARY_ID&query=TOPIC&type=txt"
   ```

4. Compare the documented built-in capability with the proposed custom solution. Prefer the smallest supported capability that meets the requirement. If Context7 lacks relevant, current, or clearly sourced coverage, consult the provider's official documentation directly and record that limit. Do not infer API behavior from a search result alone.

URL-encode query parameters that contain spaces. Context7's basic API is rate-limited and may be unavailable; a failed lookup is not evidence that the capability does not exist.
