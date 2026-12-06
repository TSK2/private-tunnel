# node:22-alpine 은 amd64(VPS) / arm64(라즈베리파이 4·5) 모두 지원
FROM node:22-alpine
WORKDIR /app
COPY package.json ./
COPY src ./src
USER node
EXPOSE 443
CMD ["node", "src/index.js"]
