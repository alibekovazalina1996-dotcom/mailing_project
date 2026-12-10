class ClientCacheMiddleware:
    """Добавляет заголовки Cache-Control для клиентского кеширования."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.method == 'GET' and response.status_code == 200:
            response['Cache-Control'] = 'public, max-age=60'
        return response
