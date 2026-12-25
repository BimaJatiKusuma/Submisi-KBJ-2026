FROM node:20-alpine

RUN apk add --no-cache iproute2 bash curl

WORKDIR /app

COPY package*.json ./
RUN npm install --production

COPY . .

EXPOSE 50051
EXPOSE 50052

CMD ["node", "src/index.js"]
