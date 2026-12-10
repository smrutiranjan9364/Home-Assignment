from rest_framework.exceptions import NotFound
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class FlexPagination(PageNumberPagination):
    """Page-number pagination with a client-selectable page size (max 100).

    A page past the end (for example after deleting the last row of the last page)
    returns the last page instead of a 404, and the response says which page it is.
    """

    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100

    def paginate_queryset(self, queryset, request, view=None):
        try:
            return super().paginate_queryset(queryset, request, view)
        except NotFound:
            paginator = self.django_paginator_class(queryset, self.get_page_size(request))
            self.page = paginator.page(paginator.num_pages)
            self.request = request
            return list(self.page)

    def get_paginated_response(self, data):
        response = super().get_paginated_response(data).data
        return Response(
            {
                "count": response["count"],
                "page": self.page.number,
                "page_size": self.page.paginator.per_page,
                "total_pages": self.page.paginator.num_pages,
                "next": response["next"],
                "previous": response["previous"],
                "results": response["results"],
            }
        )
