"""The access list that the search index stores with each passage.

The index uses it to leave out what a person cannot read. PostgreSQL is asked again before any
text is used, so an index that is a few seconds behind cannot show anything it should not.
"""

from access.grants import grants_on
from access.models import AccessGrant, principal_tag

from .models import DOCUMENT, LIBRARY, Document


def document_acl(document: Document) -> list[str]:
    library_grants = list(grants_on(LIBRARY, document.library_id))
    tags = {principal_tag("user", document.library.owner_id)}
    tags |= {g.tag for g in library_grants if g.level == AccessGrant.Level.MANAGE}
    open_to = grants_on(DOCUMENT, document.pk) if document.is_restricted else library_grants
    return sorted(tags | {grant.tag for grant in open_to})
