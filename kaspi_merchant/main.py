from fastapi import FastAPI, Depends, HTTPException
from kaspi_merchant.api import API
from kaspi_merchant.models.order_filter import OrdersFilterParams
from dotenv import load_dotenv
import os
import httpx

# Загрузка переменных окружения
load_dotenv()
AUTH_TOKEN = os.getenv("AUTH_TOKEN")

# Инициализация приложения
app = FastAPI(
    title="Kaspi.kz Merchant API",
    description="API для работы с Kaspi.kz Marketplace.",
    version="1.0.0"
)

# Зависимость - клиент Kaspi API
def get_api() -> API:
    return API(auth_token=AUTH_TOKEN)

# Обработка ошибок Kaspi API
@app.exception_handler(httpx.HTTPStatusError)
async def http_status_exception_handler(request, exc: httpx.HTTPStatusError):
    raise HTTPException(
        status_code=exc.response.status_code,
        detail=f"Kaspi API Error: {exc.response.status_code} - {exc.response.text}"
    )

# Эндпоинты

@app.get("/cities")
async def get_cities(api: API = Depends(get_api)):
    return await api.get_cities()

@app.get("/city/{point_of_service_id}")
async def get_city(point_of_service_id: str, api: API = Depends(get_api)):
    return await api.get_city_by_point_of_service_id(point_of_service_id)

@app.get("/orders")
async def get_orders(params: OrdersFilterParams = Depends(), api: API = Depends(get_api)):
    query = {
        "page[number]": params.page_number,
        "page[size]": params.page_size,
        "filter[orders][state]": params.state,
    }
    if params.status:
        query["filter[orders][status]"] = params.status
    if params.creation_date_ge:
        query["filter[orders][creationDate][$ge]"] = int(params.creation_date_ge.timestamp() * 1000)
    if params.creation_date_le:
        query["filter[orders][creationDate][$le]"] = int(params.creation_date_le.timestamp() * 1000)

    return await api.get_orders(query)

@app.get("/order/{code}")
async def get_order_by_code(code: str, api: API = Depends(get_api)):
    return await api.get_order_by_order_code(code)

@app.get("/product/{product_id}")
async def get_product(product_id: str, api: API = Depends(get_api)):
    return await api.get_product(product_id)

@app.get("/reviews")
async def get_reviews(api: API = Depends(get_api), page_number: int = 1, page_size: int = 10):
    params = {
        "page[number]": page_number,
        "page[size]": page_size,
    }
    return await api.get_reviews(params)

@app.get("/review/{order_id}")
async def get_review_by_order_id(order_id: str, api: API = Depends(get_api)):
    return await api.get_review_by_order_id(order_id)
