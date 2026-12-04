FROM openjdk:11-jre-slim
# FROM openjdk:8-jre-alpine
COPY target/*allinone.jar /agents.jar
CMD sleep 2 && java -jar /agents.jar ${SERVER_URL}
